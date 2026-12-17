"""Worker: download the official GPT-SoVITS Windows package and unpack it.

python -m server.workers.gsv_download <url> <dest_dir>

The archive is downloaded to <dest_dir>/<name>.part and resumed from there if the
connection drops or the app is closed, then unpacked with Windows' own tar (bsdtar
reads 7z) and deleted. The result reports the folder that holds api_v2.py.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def fail(msg):
    emit(type="error", message=msg)
    sys.exit(1)


def download(url, part, retries=20, report=None):
    """Download url into part, resuming what is there. report(have, total) replaces the default progress."""
    total = None
    for attempt in range(retries):
        have = part.stat().st_size if part.exists() else 0
        try:
            with requests.get(url, stream=True, timeout=30,
                              headers={"Range": f"bytes={have}-"} if have else {}) as r:
                if r.status_code == 416:      # already complete
                    return
                r.raise_for_status()
                if have and r.status_code != 206:   # server ignored the range: start over
                    have = 0
                size = int(r.headers.get("Content-Length", 0))
                total = have + size if size else total
                mode = "ab" if have else "wb"
                t0, done0, last = time.time(), have, 0
                with open(part, mode) as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                        have += len(chunk)
                        if time.time() - last > 1 and total:
                            if report:
                                report(have, total)
                            else:
                                speed = (have - done0) / max(0.1, time.time() - t0)
                                emit(type="progress", pct=round(85 * have / total, 2),
                                     stage=f"내려받는 중 {have / 2**30:.1f} / {total / 2**30:.1f}GB · {speed / 2**20:.0f}MB/s")
                            last = time.time()
                if not total or have >= total:
                    return
        except (requests.RequestException, OSError) as e:
            print(f"연결이 끊겼습니다 ({e}). 이어서 받습니다… ({attempt + 1}/{retries})", flush=True)
            time.sleep(min(60, 3 * (attempt + 1)))
    fail("내려받기가 계속 실패했습니다. 인터넷 연결을 확인하고 다시 시도해 주세요. 받은 부분은 남겨 둬서 이어서 받습니다.")


def find_root(dest):
    for p in [dest, *sorted(dest.iterdir())]:
        if p.is_dir() and (p / "api_v2.py").is_file():
            return p
    return None


def main(url, dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    name = url.rsplit("/", 1)[-1]
    archive, part = dest / name, dest / (name + ".part")
    emit(type="info", data={"package": name, "folder": str(dest)})
    if not archive.exists():
        print(f"{url} → {part}", flush=True)
        emit(type="progress", pct=0, stage="내려받기 시작")
        download(url, part)
        part.replace(archive)

    emit(type="progress", pct=86, stage="압축 푸는 중 (10분쯤 걸립니다)")
    tar = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
    tar = str(tar) if tar.exists() else shutil.which("tar")
    if not tar:
        fail(f"압축을 풀 프로그램을 찾지 못했습니다. 7-Zip으로 {archive} 을(를) 직접 풀고 설정에서 폴더를 지정해 주세요.")
    p = subprocess.run([tar, "-xf", str(archive), "-C", str(dest)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode != 0:
        print(p.stdout[-2000:] + p.stderr[-2000:], flush=True)
        fail(f"압축을 풀지 못했습니다. 7-Zip으로 {archive} 을(를) 직접 풀고 설정에서 폴더를 지정해 주세요.")
    root = find_root(dest)
    if not root:
        fail("압축은 풀었는데 api_v2.py가 있는 폴더를 찾지 못했습니다.")
    archive.unlink(missing_ok=True)
    emit(type="result", data={"path": str(root)})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(*sys.argv[1:3])
