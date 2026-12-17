"""First-run checks: is this PC ready to train, and where is GPT-SoVITS?

Everything here only looks; the one thing that changes the PC (downloading GPT-SoVITS)
runs as a job the user starts, see workers/gsv_download.py.
"""
import os
import shutil
import string
from pathlib import Path

from . import config

HF_REPO = "https://huggingface.co/lj1995/GPT-SoVITS-windows-package/resolve/main/"
# the official v2Pro package (the version our training worker drives); RTX 50 cards need their own build
GSV_PACKAGE = {"name": "GPT-SoVITS-v2pro-20250604.7z", "gb": 7.7}
GSV_PACKAGE_50 = {"name": "GPT-SoVITS-v2pro-20250604-nvidia50.7z", "gb": 8.3}


def gsv_package(gpu):
    pkg = GSV_PACKAGE_50 if gpu and "RTX 50" in gpu.get("name", "") else GSV_PACKAGE
    return {**pkg, "url": HF_REPO + pkg["name"]}


def is_gsv_folder(p):
    p = Path(p)
    return (p / "api_v2.py").is_file() and (p / "GPT_SoVITS").is_dir()


def find_gsv(extra=()):
    """GPT-SoVITS folders in the usual places: drive roots, the user's folders, next to this app.
    Looks two levels down only, so it stays quick."""
    home = Path.home()
    bases = [*extra, config.HOME / "engines", config.ROOT.parent, home, home / "Desktop", home / "Downloads",
             home / "Documents"]
    if os.name == "nt":
        bases += [Path(f"{d}:\\") for d in string.ascii_uppercase if Path(f"{d}:\\").exists()]
    seen, found = set(), []
    for b in bases:
        try:
            if not b.is_dir():
                continue
            kids = [b] + [c for c in b.iterdir() if c.is_dir() and not c.name.startswith(("$", "."))]
            for k in list(kids[1:]):
                if "sovits" in k.name.lower():   # an unpacked package often sits one folder deeper
                    kids += [c for c in k.iterdir() if c.is_dir()]
        except OSError:
            continue
        for k in kids:
            try:
                r = k.resolve()
                if r not in seen and is_gsv_folder(r):
                    seen.add(r)
                    found.append(str(r))
            except OSError:
                pass
    return found


def whisper_cached(name):
    if Path(name).is_dir():
        return True
    hub = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache/huggingface") / "hub")
    snap = hub / ("models--" + name.replace("/", "--")) / "snapshots"
    return snap.is_dir() and any(snap.iterdir())


def checks(gpu, engines):
    """A short list the setup card shows. state: ok | warn | todo."""
    s = config.load_settings()
    out = []
    if not gpu:
        out.append({"id": "gpu", "state": "warn", "title": "그래픽카드",
                    "detail": "NVIDIA 그래픽카드를 찾지 못했습니다. 학습은 어렵고, 빠른 복제와 데이터 정리는 느리지만 할 수 있습니다."})
    else:
        ok = gpu["total_gb"] >= 7.5
        out.append({"id": "gpu", "state": "ok" if ok else "warn", "title": "그래픽카드",
                    "detail": f"{gpu['name']} · {gpu['total_gb']}GB"
                              + ("" if ok else " · 학습에는 8GB 이상을 권합니다. 고급 설정에서 batch를 줄이면 될 수도 있습니다.")})
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    out.append({"id": "disk", "state": "ok" if free >= 20 else "warn", "title": "저장 공간",
                "detail": f"{free:.0f}GB 남음" + ("" if free >= 20 else " · 학습 한 번에 3GB 정도, GPT-SoVITS 설치에 20GB 정도가 필요합니다.")})
    gsv = next((e for e in engines if e["id"] == "gpt_sovits"), None)
    if gsv:
        out.append({"id": "gpt_sovits", "state": "ok" if gsv["ready"] else "todo", "title": "GPT-SoVITS",
                    "detail": (s["engines"]["gpt_sovits"].get("path") or "") if gsv["ready"]
                    else gsv["note"] if s["engines"]["gpt_sovits"].get("path")
                    else "아직 연결하지 않았습니다. 학습과 빠른 복제에 필요합니다."})
    wm = s.get("whisper_model", "")
    cached = whisper_cached(wm)
    out.append({"id": "whisper", "state": "ok" if cached else "warn", "title": "받아쓰기 모델",
                "detail": "내려받아 둠" if cached else "처음 데이터를 정리할 때 자동으로 내려받습니다 (약 1.6GB, 몇 분 걸립니다)."})
    has_ff = bool(shutil.which("ffmpeg"))
    out.append({"id": "ffmpeg", "state": "ok" if has_ff else "warn", "title": "ffmpeg (선택)",
                "detail": "있음" if has_ff else "없어도 됩니다. 있으면 mp3·m4a 변환이 더 빠르고 안정적입니다."})
    return out
