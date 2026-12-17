"""Base models the user adds to the LLM tab: the check that decides whether one can be trained here, a
model folder on the PC, and a Hugging Face repository (through a local stand-in for the hub)."""
import http.server
import json
import threading
import time

import pytest
import requests

from conftest import start_server
from server import llm_bases

TEMPLATE = {"chat_template": "{% for m in messages %}{{ m.content }}{% endfor %}"}
QWEN = {"model_type": "qwen2", "architectures": ["Qwen2ForCausalLM"], "torch_dtype": "bfloat16"}


def ok_names(*more):
    return ["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", *more]


def test_a_chat_model_passes_and_its_size_is_estimated():
    r = llm_bases.check(QWEN, ok_names(), [8 * 10 ** 9], TEMPLATE)
    assert r["ok"] and not r["problems"] and r["arch"] == "Qwen2"
    assert r["params_b"] == 4.0 and r["vram_gb"] == 7            # about the built-in 4B models' 8GB
    r = llm_bases.check({**QWEN, "torch_dtype": "float32"}, ok_names(), [8 * 10 ** 9], TEMPLATE)
    assert r["params_b"] == 2.0                                  # 4 bytes a weight
    # a separate template file counts as well
    assert llm_bases.check(QWEN, ok_names("chat_template.jinja"), [10 ** 9], {})["ok"]


@pytest.mark.parametrize("cfg, names, tok, words", [
    (None, ["model-q4_k_m.gguf"], None, "GGUF"),                                       # what Ollama uses
    (None, ["README.md"], None, "config.json"),
    ({**QWEN, "auto_map": {"AutoModelForCausalLM": "modeling_x.X"}}, ok_names(), TEMPLATE, "별도 코드"),
    ({"model_type": "phi3"}, ok_names(), TEMPLATE, "phi3"),
    ({**QWEN, "quantization_config": {"quant_method": "gptq"}}, ok_names(), TEMPLATE, "양자화"),
    (QWEN, ["config.json", "pytorch_model.bin", "tokenizer.json"], TEMPLATE, ".bin"),
    (QWEN, ["config.json", "model.safetensors"], TEMPLATE, "토크나이저"),
    (QWEN, ok_names(), {}, "chat template"),                                           # a base, not a chat model
])
def test_what_cannot_be_trained_says_why(cfg, names, tok, words):
    r = llm_bases.check(cfg, names, [10 ** 9], tok)
    assert not r["ok"] and any(words in p for p in r["problems"]), r["problems"]


def test_repository_names_and_addresses():
    for text in ["Qwen/Qwen2.5-7B-Instruct", " https://huggingface.co/Qwen/Qwen2.5-7B-Instruct ",
                 "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/tree/main", "hf.co/Qwen/Qwen2.5-7B-Instruct"]:
        assert llm_bases.parse_repo(text) == "Qwen/Qwen2.5-7B-Instruct", text
    for bad in ["", "Qwen", "https://huggingface.co/datasets/a/b", "a b/c"]:
        with pytest.raises(ValueError):
            llm_bases.parse_repo(bad)


def model_folder(d, cfg=QWEN, tok=TEMPLATE):
    d.mkdir(parents=True)
    (d / "config.json").write_text(json.dumps(cfg))
    (d / "tokenizer_config.json").write_text(json.dumps(tok))
    (d / "tokenizer.json").write_text("{}")
    (d / "model.safetensors").write_bytes(b"\0" * 4000)
    return d


def test_a_folder_and_a_hugging_face_cache_folder(tmp_path):
    d = model_folder(tmp_path / "Qwen2.5-0.5B-Instruct")
    r = llm_bases.inspect_folder(f'"{d}"')                        # pasted with quotes from Explorer
    assert r["ok"] and r["path"] == str(d.resolve()) and r["name"] == "Qwen2.5-0.5B-Instruct"
    cache = tmp_path / "models--Org--Name"
    model_folder(cache / "snapshots" / "abc123")
    assert llm_bases.inspect_folder(str(cache))["path"].endswith("abc123")   # the one model folder inside
    with pytest.raises(ValueError):
        llm_bases.inspect_folder(str(tmp_path / "nope"))
    (tmp_path / "gguf").mkdir()
    (tmp_path / "gguf" / "m.gguf").write_bytes(b"GGUF")
    assert "GGUF" in llm_bases.inspect_folder(str(tmp_path / "gguf"))["problems"][0]


# ------------------------------------------------------------------ through the server, with a stand-in hub
SHA = "a" * 40
REPO_FILES = {"config.json": json.dumps(QWEN).encode(), "tokenizer_config.json": json.dumps(TEMPLATE).encode(),
              "tokenizer.json": b"{}", "model.safetensors": b"\1" * 6000, "README.md": b"# hi",
              "onnx/model.onnx": b"x" * 3000, "onnx/config.json": b"{}"}


def fake_hub():
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, body, code=200):
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            p = self.path.split("?")[0]
            if p.startswith("/api/models/"):
                repo = p[len("/api/models/"):]
                if "/tree/" in repo:
                    return self.send(json.dumps([{"type": "file", "path": k, "size": len(v)} for k, v in REPO_FILES.items()]).encode())
                if repo == "Org/Chat-1B":
                    return self.send(json.dumps({"id": repo, "sha": SHA, "gated": False, "cardData": {"license": "apache-2.0"}}).encode())
                if repo == "Org/Gated":
                    return self.send(json.dumps({"id": repo, "sha": SHA, "gated": "manual"}).encode())
                return self.send(b'{"error": "not found"}', 404)
            path = p.split(f"/resolve/{SHA}/", 1)[1]
            data = REPO_FILES[path]
            rng = self.headers.get("Range")
            start = int(rng.split("=")[1].split("-")[0]) if rng else 0
            self.send(data[start:], 206 if rng else 200)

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


def test_adding_using_and_removing_models(tmp_path):
    httpd, hub = fake_hub()
    home = tmp_path / "home"
    url, proc = start_server(home, STUDIO_HF_BASE=hub, PIP_NO_INDEX="1")
    try:
        # a repository: checked, pinned, listed, downloaded like the built-in models
        r = requests.post(f"{url}/api/llm/bases/check", json={"source": "hub", "where": "https://huggingface.co/Org/Chat-1B"}).json()
        assert r["ok"] and r["revision"] == SHA and r["commercial"] and r["license"] == "apache-2.0"
        assert r["gb"] == round(sum(len(v) for k, v in REPO_FILES.items() if "/" not in k and k != "README.md") / 2 ** 30, 2)
        e = requests.post(f"{url}/api/llm/bases", json={"source": "hub", "where": "Org/Chat-1B", "name": "내 1B"}).json()
        hid = e["id"]
        assert e["kind"] == "llm" and e["name"] == "내 1B" and "직접 추가" in e["tags"] and e["custom"]["repo"] == "Org/Chat-1B"
        assert [t["what"] for t in e["todo"]] == ["files", "env"]
        again = requests.post(f"{url}/api/llm/bases", json={"source": "hub", "where": "Org/Chat-1B"})
        assert again.status_code == 400 and "이미" in again.json()["detail"]
        assert hid in {f["id"] for f in requests.get(f"{url}/api/model-files").json()}
        j = wait(url, requests.post(f"{url}/api/model-files/{hid}/download").json()["id"])   # in the worker's own process
        assert j["status"] == "done", j["log_tail"]
        d = home / "engines" / "weights" / hid
        assert (d / "model.safetensors").read_bytes() == REPO_FILES["model.safetensors"]
        assert not (d / "onnx").exists() and not (d / "README.md").exists()
        e = {x["id"]: x for x in requests.get(f"{url}/api/engines").json()}[hid]
        assert [t["what"] for t in e["todo"]] == ["env"]           # files in; the shared LLM environment still to install

        # refused before anything is listed
        g = requests.post(f"{url}/api/llm/bases", json={"source": "hub", "where": "Org/Gated"})
        assert g.status_code == 400 and "약관" in g.json()["detail"]
        assert requests.post(f"{url}/api/llm/bases/check", json={"source": "hub", "where": "Org/Nope"}).status_code == 400

        # a folder: used where it is
        f = model_folder(tmp_path / "Chat-0.5B")
        e2 = requests.post(f"{url}/api/llm/bases", json={"source": "folder", "where": str(f)}).json()
        assert e2["custom"]["source"] == "folder" and e2["files"] is None and [t["what"] for t in e2["todo"]] == ["env"]
        assert e2["base_gb"] == e2["custom"]["gb"]
        bad = requests.post(f"{url}/api/llm/bases", json={"source": "folder", "where": str(tmp_path / "Chat-0.5B" / "tokenizer.json")})
        assert bad.status_code == 400

        # a model trained on it keeps it on the list
        (home / "models" / "m1").mkdir(parents=True)
        (home / "models" / "m1" / "model.json").write_text(json.dumps({"id": "m1", "name": "내 말투", "engine": e2["id"]}))
        r = requests.delete(f"{url}/api/llm/bases/{e2['id']}")
        assert r.status_code == 409 and "내 말투" in r.json()["detail"]
        (home / "models" / "m1" / "model.json").unlink()
        assert requests.delete(f"{url}/api/llm/bases/{e2['id']}").json()["ok"] and f.exists()   # the folder stays
        assert requests.delete(f"{url}/api/llm/bases/{hid}").json()["ok"] and not d.exists()     # downloads go
        ids = {x["id"] for x in requests.get(f"{url}/api/engines").json()}
        assert hid not in ids and e2["id"] not in ids
        assert hid not in {x["id"] for x in requests.get(f"{url}/api/model-files").json()}
        assert requests.delete(f"{url}/api/llm/bases/qwen3_4b").status_code == 404      # built-in ones stay
    finally:
        proc.kill()
        proc.wait()
        httpd.shutdown()


def test_an_added_folder_is_what_the_workers_read(tmp_path, monkeypatch):
    from server import engines
    c = {"id": "my_test", "name": "T", "source": "folder", "path": str(tmp_path / "m"), "arch": "Qwen2",
         "params_b": 0.5, "vram_gb": 4, "gb": 1.0, "license": "apache-2.0"}
    e = engines.custom_llm(c)
    assert e._env() == {"LLM_FILES": str(tmp_path / "m")} and e.base_gb() == 1.0
    st = e.status(None)
    assert not st["ready"] and "찾지 못했습니다" in st["note"]             # the folder was moved away
    model_folder(tmp_path / "m")
    assert "찾지 못했습니다" not in e.status(None)["note"]
    job = e.train_job(tmp_path / "out", tmp_path / "clips.json", {"options": {}, "system": "s"})
    assert job["env"]["LLM_FILES"] == str(tmp_path / "m")
