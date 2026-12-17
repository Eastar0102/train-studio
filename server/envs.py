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
    "f5_tts": {
        "name": "F5-TTS 실행 도구",
        "gb": 6,
        "steps": [
            {"label": "PyTorch (CUDA)", "packages": ["torch==2.8.0", "torchaudio==2.8.0"], "index": TORCH_CUDA},
            {"label": "f5-tts", "packages": ["f5-tts==1.2.0", "torchcodec==0.7.0"]},
        ],
        "check": "import torch; from f5_tts.api import F5TTS; print(torch.__version__, torch.cuda.is_available())",
    },
    "cosyvoice2": {
        "name": "CosyVoice 2 실행 도구",
        "gb": 7,
        # CosyVoice is not published as a package: its code comes from GitHub at a fixed commit (checked by
        # SHA-256), with Matcha-TTS which it uses. Packages are the official list cut down to what speaking
        # needs, at versions with ready-made Windows wheels for this Python.
        "sources": [
            {"name": "CosyVoice", "url": "https://codeload.github.com/FunAudioLLM/CosyVoice/zip/074ca6dc9e80a2f424f1f74b48bdd7d3fea531cc",
             "sha256": "4e7b1ce909f97abcc8afa0a890f92ccf2839ff435c698d4f04a1ba7aa71a022f", "license": "Apache-2.0"},
            {"name": "Matcha-TTS", "url": "https://codeload.github.com/shivammehta25/Matcha-TTS/zip/dd9105b34bf2be2230f4aa1e4769fb586a3c824e",
             "sha256": "75701744385a813822b2561b02562e4efe5e241d0142c21969642fcb15f61c15", "license": "MIT"},
        ],
        "steps": [
            {"label": "PyTorch (CUDA)", "packages": ["torch==2.8.0", "torchaudio==2.8.0"], "index": TORCH_CUDA},
            {"label": "CosyVoice 의존 패키지", "packages": [
                "numpy==1.26.4", "conformer==0.3.2", "diffusers==0.31.0", "HyperPyYAML==1.2.3", "inflect==7.3.1",
                "librosa==0.10.2", "lightning==2.2.4", "hydra-core==1.3.2", "omegaconf==2.3.0", "matplotlib==3.9.2",
                "modelscope==1.20.0", "onnxruntime==1.18.0", "openai-whisper==20231117", "pyarrow==18.1.0",
                "pyworld==0.3.5", "transformers==4.51.3", "x-transformers==2.11.24", "wetext==0.0.4", "rich==13.7.1",
                "gdown==5.1.0", "wget==3.2", "soundfile==0.12.1", "einops>=0.8", "tiktoken>=0.7", "regex>=2024.1",
                "scipy>=1.13"]},
        ],
        "check": "import torch; from cosyvoice.cli.cosyvoice import CosyVoice2; print(torch.__version__, torch.cuda.is_available())",
    },
    "llm": {
        "name": "LLM 실행 도구 (모든 LLM이 같이 씁니다)",
        "gb": 6,
        # versions llama.cpp's GGUF converter is tested with (its requirements-convert_hf_to_gguf.txt);
        # the converter and its gguf library come from llama.cpp at a fixed commit
        "sources": [
            {"name": "llama.cpp", "url": "https://codeload.github.com/ggml-org/llama.cpp/zip/1579b02545274244eb159d204218d8dfab37baf0",
             "sha256": "67a9a937ba5b4545e480368cdd0a700cecdc61cd043b3d35ccdaf9aede3922af", "license": "MIT",
             "path": "gguf-py"},
        ],
        "steps": [
            {"label": "PyTorch (CUDA)", "packages": ["torch==2.8.0"], "index": TORCH_CUDA},
            {"label": "transformers · peft · bitsandbytes", "packages": [
                "transformers==4.57.6", "peft==0.18.1", "accelerate==1.12.0", "bitsandbytes==0.48.2",
                "safetensors==0.6.2", "sentencepiece==0.2.1", "protobuf==4.25.8", "numpy==2.2.6", "pyyaml>=6.0",
                "tqdm>=4.66", "requests>=2.31"]},
        ],
        "check": "import torch, transformers, peft, bitsandbytes, gguf; print(torch.__version__, torch.cuda.is_available())",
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


def site_packages(eid):
    d = folder(eid)
    return d / "Lib" / "site-packages" if os.name == "nt" else next((d / "lib").glob("python*/site-packages"), d / "lib")


def public(eid):
    s = SPECS[eid]
    pk = [p for st in s["steps"] for p in st["packages"]]
    return {"id": eid, "name": s["name"], "gb": s["gb"], "state": state(eid), "folder": str(folder(eid)),
            "packages": pk[:3] + ([f"외 {len(pk) - 3}개"] if len(pk) > 3 else []),
            "sources": [{"name": x["name"], "url": x["url"], "license": x["license"]} for x in s.get("sources", [])]}


def source_dir(eid, name):
    """Where a pinned source of an environment is unpacked (e.g. llama.cpp for the GGUF converter)."""
    return folder(eid) / "src" / name
