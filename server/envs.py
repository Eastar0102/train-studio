"""Each connected model runs in its own Python environment, so their libraries never clash
with each other or with the studio's own.

<data>/engines/envs/<id> is a venv made from the Python the studio runs on. Installing it is a job
the user starts (workers/env_install.py); studio-env.json is written last, once the packages import,
and holds the spec it was made from, so a changed spec asks for a new install.
"""
import hashlib
import json
import os
from pathlib import Path

from . import config
from .store import read_json

TORCH_CUDA = "https://download.pytorch.org/whl/cu128"   # also runs RTX 50 cards

SPECS = {
    "xtts": {
        "name": "XTTS v2 실행 도구",
        "gb": 6,   # torch with CUDA is most of it
        "steps": [
            {"label": "PyTorch (CUDA)", "packages": ["torch==2.8.0", "torchaudio==2.8.0"], "index": TORCH_CUDA},
            {"label": "coqui-tts", "packages": ["coqui-tts==0.28.0", "safetensors>=0.4"]},
        ],
        "check": "import torch, torchaudio, safetensors; from TTS.tts.models.xtts import Xtts; "
                 "from TTS.tts.layers.xtts.trainer.gpt_trainer import GPTTrainer; print(torch.__version__, torch.cuda.is_available())",
    },
}


def folder(eid):
    return config.HOME / "engines" / "envs" / eid


def python(eid):
    d = folder(eid)
    return d / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def spec_hash(eid):
    return hashlib.sha256(json.dumps(SPECS[eid], sort_keys=True).encode()).hexdigest()[:16]


def state(eid):
    """none · partial (started, not finished, or made from an older spec) · ready"""
    d = folder(eid)
    if not d.exists():
        return "none"
    mark = read_json(d / "studio-env.json")
    if mark and mark.get("spec") == spec_hash(eid) and python(eid).exists():
        return "ready"
    return "partial"


def public(eid):
    s = SPECS[eid]
    return {"id": eid, "name": s["name"], "gb": s["gb"], "state": state(eid), "folder": str(folder(eid)),
            "packages": [p for st in s["steps"] for p in st["packages"]]}
