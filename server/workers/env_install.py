"""Worker: make a model's own Python environment and install its pinned packages.

python -m server.workers.env_install <engine_id>

Runs again safely after a stop: the venv is kept and pip skips what is already in. studio-env.json
is written only after the packages import, so a folder without it is an unfinished install.
"""
import json
import subprocess
import sys
import time

import hashlib
import shutil
import zipfile
from pathlib import Path

from server import envs
from server.workers.gsv_download import download, emit, fail

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(cmd, stage, lo, hi):
    """Run a command, pass its output to the log and move the bar from lo toward hi meanwhile."""
    emit(type="progress", pct=lo, stage=stage)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace", creationflags=NO_WINDOW)
    n = 0
    for line in p.stdout:
        line = line.rstrip()
        if line:
            print(line, flush=True)
            n += 1
            if n % 5 == 0:   # pip gives no total: creep toward hi
                emit(type="progress", pct=round(hi - (hi - lo) * 0.97 ** (n / 5), 1), stage=stage)
    return p.wait()


def main(eid):
    spec = envs.SPECS[eid]
    d, py = envs.folder(eid), envs.python(eid)
    d.parent.mkdir(parents=True, exist_ok=True)
    (d / "studio-env.json").unlink(missing_ok=True)
    emit(type="info", data={"folder": str(d), "packages": envs.public(eid)["packages"]})
    if not py.exists():
        base = getattr(sys, "_base_executable", sys.executable)   # the Python the studio's venv was made from
        if run([base, "-m", "venv", str(d)], "실행 환경 만드는 중", 0, 5) != 0 or not py.exists():
            fail("실행 환경을 만들지 못했습니다. 자세한 기록을 확인해 주세요.")
    for src in spec.get("sources", []):   # code that is not a package: a fixed commit, checked, unpacked
        out = d / "src" / src["name"]
        if not (out / ".studio-ok").exists():
            emit(type="progress", pct=5, stage=f"{src['name']} 코드 받는 중")
            part = d / "src" / f"{src['name']}.zip.part"
            part.parent.mkdir(parents=True, exist_ok=True)
            download(src["url"], part, report=lambda got, size: None)
            h = hashlib.sha256(part.read_bytes()).hexdigest()
            if h != src["sha256"]:
                part.unlink(missing_ok=True)
                fail(f"{src['name']} 코드가 예상한 것과 달라서 지웠습니다. 잠시 뒤 다시 해 주세요.")
            shutil.rmtree(out, ignore_errors=True)
            with zipfile.ZipFile(part) as z:
                top = z.namelist()[0].split("/")[0]
                z.extractall(d / "src")
            (d / "src" / top).rename(out)
            part.unlink()
            (out / ".studio-ok").write_text(src["sha256"], encoding="utf-8")
        print(f"{src['name']}: {out}", flush=True)
    if spec.get("sources"):   # put the code on the environment's import path
        sp = envs.site_packages(eid)
        sp.mkdir(parents=True, exist_ok=True)
        (sp / "studio-sources.pth").write_text("".join(f"{d / 'src' / x['name'] / x.get('path', '')}\n" for x in spec["sources"]),
                                                encoding="utf-8")
    pip = [str(py), "-m", "pip", "install", "--disable-pip-version-check", "--no-input"]
    run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip"], "pip 준비하는 중", 5, 8)
    steps = spec["steps"]
    for i, st in enumerate(steps):
        lo = 8 + 85 * i / len(steps)
        hi = 8 + 85 * (i + 1) / len(steps)
        extra = ["--index-url", st["index"], "--extra-index-url", "https://pypi.org/simple"] if st.get("index") else []
        for attempt in range(3):
            if run(pip + extra + st["packages"], f"{st['label']} 설치하는 중", lo, hi) == 0:
                break
            print(f"설치가 실패했습니다. 다시 해 봅니다… ({attempt + 1}/3)", flush=True)
            time.sleep(5)
        else:
            fail(f"{st['label']}을(를) 설치하지 못했습니다. 인터넷 연결과 저장 공간을 확인하고 다시 눌러 주세요. 받은 부분은 남아 있습니다.")
    emit(type="progress", pct=95, stage="불러와지는지 확인하는 중")
    p = subprocess.run([str(py), "-c", spec["check"]], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", creationflags=NO_WINDOW)
    print((p.stdout + p.stderr).strip()[-3000:], flush=True)
    if p.returncode != 0:
        fail("설치는 끝났지만 불러오지 못했습니다. 자세한 기록을 확인해 주세요.")
    (d / "studio-env.json").write_text(json.dumps({"spec": envs.spec_hash(eid), "done_at": time.time(),
                                                   "check": p.stdout.strip()}, ensure_ascii=False), encoding="utf-8")
    emit(type="result", data={"folder": str(d), "check": p.stdout.strip()})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(sys.argv[1])
