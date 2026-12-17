"""Worker: download the files of one Hugging Face model repository, pinned to a revision.

python -m server.workers.hf_download <engine_id>

Reads which repository, revision and files from server/model_files.py. Each file goes to
<folder>/<path>.part first and is resumed from there if the connection drops or the app closes;
large files are checked against their SHA-256 before they are kept. manifest.json is written
last, so a folder without one is an unfinished download. Nothing downloaded is run or loaded.
env STUDIO_HF_BASE  another address for the hub (tests use a local server)
"""
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

import requests

from server import model_files
from server.workers.gsv_download import download, emit, fail

HUB = os.environ.get("STUDIO_HF_BASE", "https://huggingface.co").rstrip("/")


def listing(repo, revision):
    for attempt in range(5):
        try:
            r = requests.get(f"{HUB}/api/models/{repo}/tree/{revision}?recursive=true", timeout=30)
            if r.status_code == 429:
                raise requests.RequestException("too many requests")
            r.raise_for_status()
            return [f for f in r.json() if f.get("type") == "file"]
        except (requests.RequestException, ValueError) as e:
            print(f"파일 목록을 받지 못했습니다 ({e}). 다시 해 봅니다… ({attempt + 1}/5)", flush=True)
            time.sleep(5 * (attempt + 1))
    fail("Hugging Face에서 파일 목록을 받지 못했습니다. 인터넷 연결을 확인하고 잠시 뒤 다시 해 주세요.")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def main(eid):
    spec = model_files.CATALOG[eid]
    dest = model_files.folder(eid)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "manifest.json").unlink(missing_ok=True)   # unfinished until every file is in
    emit(type="progress", pct=0, stage="받을 파일 확인하는 중")
    files = []
    for part in model_files.parts(eid):   # the main repository, then extra ones (each into its subfolder)
        for f in listing(part["repo"], part["revision"]):
            if model_files.wanted(f["path"], part):
                files.append({**f, "src": f["path"], "path": f"{part['sub']}/{f['path']}" if part["sub"] else f["path"],
                              "repo": part["repo"], "revision": part["revision"]})
    if not files:
        fail("받을 파일을 찾지 못했습니다.")
    total = sum(f["size"] for f in files)
    have = lambda f: (dest / f["path"]).is_file() and (dest / f["path"]).stat().st_size == f["size"]
    left = sum(f["size"] for f in files if not have(f))
    free = shutil.disk_usage(dest).free
    if left > free - 1024 ** 3:     # keep 1GB spare
        fail(f"저장 공간이 부족합니다. {left / 2**30:.1f}GB를 더 받아야 하는데 {free / 2**30:.1f}GB만 남았습니다.")
    emit(type="info", data={"repo": spec["repo"], "revision": spec["revision"], "files": len(files),
                            "total_gb": round(total / 2**30, 2), "folder": str(dest)})
    print(f"{spec['repo']}@{spec['revision'][:8]}: 파일 {len(files)}개, {total / 2**30:.2f}GB → {dest}", flush=True)

    done = sum(f["size"] for f in files if have(f))
    t0, start = time.time(), done
    for f in files:
        out = dest / f["path"]
        if have(f):
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.name + ".part")
        url = f"{HUB}/{f['repo']}/resolve/{f['revision']}/{f['src']}"
        base = done

        def report(got, size, name=f["path"]):
            now = base + got
            speed = (now - start) / max(0.1, time.time() - t0)
            emit(type="progress", pct=round(97 * now / total, 2),
                 stage=f"{name} · {now / 2**30:.2f} / {total / 2**30:.2f}GB · {speed / 2**20:.0f}MB/s")

        download(url, part, report=report)
        if part.stat().st_size != f["size"]:
            part.unlink(missing_ok=True)
            fail(f"‘{f['path']}’ 파일 크기가 맞지 않아서 지웠습니다. 다시 받아 주세요.")
        oid = (f.get("lfs") or {}).get("oid")
        if oid:
            emit(type="progress", pct=round(97 * (base + f["size"]) / total, 2), stage=f"{f['path']} 확인하는 중")
            if sha256(part) != oid:
                part.unlink(missing_ok=True)
                fail(f"‘{f['path']}’ 파일이 손상돼서 지웠습니다. 다시 받아 주세요.")
        part.replace(out)
        done = base + f["size"]

    (dest / "manifest.json").write_text(json.dumps({
        "repo": spec["repo"], "revision": spec["revision"], "done_at": time.time(),
        "parts": [{"repo": p["repo"], "revision": p["revision"], "sub": p["sub"]} for p in model_files.parts(eid)],
        "files": [{"path": f["path"], "size": f["size"]} for f in files],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    emit(type="result", data={"folder": str(dest), "files": len(files), "gb": round(total / 2**30, 2)})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(sys.argv[1])
