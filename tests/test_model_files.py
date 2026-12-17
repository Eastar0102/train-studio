"""Model files for engines not connected yet: the right files are picked, a download resumes and is
checked, and the server lists, downloads and deletes them. Uses a local stand-in for Hugging Face."""
import hashlib
import http.server
import json
import os
import threading
import time

import requests

from conftest import start_server
from server import model_files

# real file lists of the pinned revisions (sizes in bytes, from the hub's tree API)
REPOS = {
    "f5_tts": ["F5TTS_Base/model_1200000.pt", "F5TTS_Base/model_1200000.safetensors", "F5TTS_Base/vocab.txt",
               "F5TTS_Base_bigvgan/model_1250000.pt", "F5TTS_v1_Base/model_1250000.safetensors", "F5TTS_v1_Base/vocab.txt",
               "F5TTS_v1_Base_no_zero_init/model_1250000.safetensors", "README.md", ".gitattributes"],
    "cosyvoice2": ["CosyVoice-BlankEN/model.safetensors", "CosyVoice-BlankEN/config.json", "asset/dingding.png",
                   "campplus.onnx", "cosyvoice2.yaml", "flow.decoder.estimator.fp32.onnx", "flow.pt", "hift.pt",
                   "llm.pt", "speech_tokenizer_v2.batch.onnx", "speech_tokenizer_v2.onnx", "README.md"],
    "xtts": ["config.json", "dvae.pth", "mel_stats.pth", "model.pth", "samples/en_sample.wav", "speakers_xtts.pth",
             "vocab.json", "LICENSE.txt"],
}


def test_only_the_needed_files_are_picked():
    pick = {k: [p for p in v if model_files.wanted(p, model_files.CATALOG[k])] for k, v in REPOS.items()}
    assert pick["f5_tts"] == ["F5TTS_v1_Base/model_1250000.safetensors", "F5TTS_v1_Base/vocab.txt", "README.md"]
    assert "asset/dingding.png" not in pick["cosyvoice2"] and "speech_tokenizer_v2.batch.onnx" not in pick["cosyvoice2"]
    assert "flow.decoder.estimator.fp32.onnx" not in pick["cosyvoice2"]
    assert {"llm.pt", "flow.pt", "hift.pt", "speech_tokenizer_v2.onnx", "CosyVoice-BlankEN/model.safetensors"} <= set(pick["cosyvoice2"])
    assert "samples/en_sample.wav" not in pick["xtts"] and "model.pth" in pick["xtts"]
    for spec in model_files.CATALOG.values():
        assert len(spec["revision"]) == 40            # pinned to a commit, not a branch


def fake_hub(files, corrupt=()):
    """Serves the tree API and resolve URLs; every file's first request is cut off halfway."""
    cut = set()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if "/api/models/" in self.path:
                body = json.dumps([{"type": "file", "path": p, "size": len(d),
                                    **({"lfs": {"oid": hashlib.sha256(d).hexdigest()}} if len(d) > 1000 else {})}
                                   for p, d in files.items()]).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            path = self.path.split("/resolve/", 1)[1].split("/", 1)[1]
            data = files[path]
            if path in corrupt:
                data = bytes(len(data))
            rng = self.headers.get("Range")
            start = int(rng.split("=")[1].split("-")[0]) if rng else 0
            body = data[start:]
            self.send_response(206 if rng else 200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if path not in cut and len(body) > 1000:
                cut.add(path)
                self.wfile.write(body[: len(body) // 2])
                return
            self.wfile.write(body)

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def wait(url, jid):
    for _ in range(300):
        j = requests.get(f"{url}/api/jobs/{jid}").json()
        if j["status"] in ("done", "failed", "canceled"):
            return j
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_download_list_and_delete(tmp_path):
    files = {"config.json": b"{}", "model.pth": os.urandom(3 << 20), "samples/en_sample.wav": b"x" * 5000,
             "vocab.json": b'{"a": 1}'}
    httpd, hub = fake_hub(files)
    url, proc = start_server(tmp_path, STUDIO_HF_BASE=hub)
    try:
        listed = {f["id"]: f for f in requests.get(f"{url}/api/model-files").json()}
        assert set(listed) == {"f5_tts", "cosyvoice2", "xtts", "qwen3_1_7b", "qwen3_4b", "qwen3_8b", "gemma3_4b", "gemma3_12b"} and listed["xtts"]["state"] == "none"
        assert listed["cosyvoice2"]["commercial"] and not listed["xtts"]["commercial"]

        job = requests.post(f"{url}/api/model-files/xtts/download").json()
        j = wait(url, job["id"])
        assert j["status"] == "done", j["log_tail"]
        assert any("이어서 받습니다" in l for l in j["log_tail"])         # the cut-off download was resumed
        d = tmp_path / "engines" / "weights" / "xtts"
        assert (d / "model.pth").read_bytes() == files["model.pth"]
        assert not (d / "samples").exists() and not list(d.rglob("*.part"))
        f = {x["id"]: x for x in requests.get(f"{url}/api/model-files").json()}["xtts"]
        assert f["state"] == "ready" and len(f["files"]) == 3 and f["size_mb"] == 3
        eng = {e["id"]: e for e in requests.get(f"{url}/api/engines").json()}
        # files in, but XTTS also needs its own environment before it is ready
        assert not eng["xtts"]["ready"] and [t["what"] for t in eng["xtts"]["todo"]] == ["env"]

        (d / "model.pth").write_bytes(b"short")                           # damaged afterwards: no longer ready
        assert {x["id"]: x for x in requests.get(f"{url}/api/model-files").json()}["xtts"]["state"] == "partial"

        r = requests.delete(f"{url}/api/model-files/xtts").json()
        assert r["ok"] and not d.exists()
        assert requests.post(f"{url}/api/model-files/nope/download").status_code == 404
    finally:
        proc.kill()
        proc.wait()
        httpd.shutdown()


def test_corrupt_file_is_not_kept(tmp_path):
    files = {"config.json": b"{}", "model.pth": os.urandom(2 << 20)}
    httpd, hub = fake_hub(files, corrupt={"model.pth"})
    url, proc = start_server(tmp_path, STUDIO_HF_BASE=hub)
    try:
        j = wait(url, requests.post(f"{url}/api/model-files/xtts/download").json()["id"])
        assert j["status"] == "failed" and "손상" in j["error"]
        d = tmp_path / "engines" / "weights" / "xtts"
        assert not (d / "model.pth").exists() and not (d / "manifest.json").exists()
        assert {x["id"]: x for x in requests.get(f"{url}/api/model-files").json()}["xtts"]["state"] == "partial"
    finally:
        proc.kill()
        proc.wait()
        httpd.shutdown()
