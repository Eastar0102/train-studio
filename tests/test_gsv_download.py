"""GPT-SoVITS download worker: resumes a cut-off download, unpacks the 7z with Windows tar, finds api_v2.py."""
import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from server import setup

TAR = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Serves files with Range support; the first full request is cut off halfway."""
    cut = {"done": False}

    def log_message(self, *a):
        pass

    def do_GET(self):
        data = (Path(self.directory) / self.path.lstrip("/")).read_bytes()
        rng = self.headers.get("Range")
        start = int(rng.split("=")[1].split("-")[0]) if rng else 0
        body = data[start:]
        self.send_response(206 if rng else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not self.cut["done"]:
            self.cut["done"] = True
            self.wfile.write(body[: len(body) // 2])   # then drop the connection
            return
        self.wfile.write(body)


@pytest.mark.skipif(not TAR.exists(), reason="needs Windows tar")
def test_download_resumes_and_unpacks(tmp_path):
    src = tmp_path / "src" / "GPT-SoVITS-test"
    (src / "GPT_SoVITS").mkdir(parents=True)
    (src / "api_v2.py").write_text("# api", encoding="utf-8")
    (src / "GPT_SoVITS" / "big.bin").write_bytes(os.urandom(3 << 20))
    serve = tmp_path / "serve"
    serve.mkdir()
    subprocess.run([str(TAR), "--format", "7zip", "-cf", str(serve / "pkg.7z"), "-C", str(src.parent), src.name], check=True)

    handler = lambda *a, **k: RangeHandler(*a, directory=str(serve), **k)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        dest = tmp_path / "engines"
        p = subprocess.run([sys.executable, "-m", "server.workers.gsv_download",
                            f"http://127.0.0.1:{httpd.server_address[1]}/pkg.7z", str(dest)],
                           capture_output=True, text=True, encoding="utf-8", timeout=120,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    finally:
        httpd.shutdown()
    assert p.returncode == 0, p.stdout + p.stderr
    assert "이어서 받을게요" in p.stdout                     # the cut-off was noticed and resumed
    result = [json.loads(line[2:]) for line in p.stdout.splitlines() if line.startswith("@@") and '"result"' in line][0]
    root = Path(result["data"]["path"])
    assert root.name == "GPT-SoVITS-test" and setup.is_gsv_folder(root)
    assert (root / "GPT_SoVITS" / "big.bin").read_bytes() == (src / "GPT_SoVITS" / "big.bin").read_bytes()
    assert not list(dest.glob("*.7z*"))                       # the archive is removed after unpacking


def test_setup_endpoints(server, tmp_path):
    import requests
    before = requests.get(f"{server}/api/settings").json()
    try:
        _check_setup_endpoints(server, tmp_path)
    finally:   # the server is shared by other tests: put the GPT-SoVITS folder back
        requests.put(f"{server}/api/settings", json={"engines": before["engines"]})


def _check_setup_endpoints(server, tmp_path):
    import requests
    st = requests.get(f"{server}/api/setup").json()
    assert {c["id"] for c in st["checks"]} >= {"gpu", "disk", "gpt_sovits", "whisper"}
    assert st["package"]["url"].startswith("https://huggingface.co/lj1995/GPT-SoVITS-windows-package/")
    assert requests.post(f"{server}/api/setup/gsv", json={"path": str(tmp_path)}).status_code == 400
    fake = tmp_path / "gsv"
    (fake / "GPT_SoVITS").mkdir(parents=True)
    (fake / "api_v2.py").write_text("", encoding="utf-8")
    r = requests.post(f"{server}/api/setup/gsv", json={"path": str(fake)})
    assert r.ok and r.json()["settings"]["engines"]["gpt_sovits"]["path"] == str(fake.resolve())
