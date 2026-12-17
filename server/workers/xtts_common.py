"""What the XTTS training and speaking workers share. Runs inside the XTTS environment (envs.py),
so it uses only the standard library and that environment's packages, never the studio's modules.

env XTTS_FILES  folder of the downloaded official files (model_files.py): config.json, model.pth,
                vocab.json, dvae.pth, mel_stats.pth, speakers_xtts.pth
"""
import json
import os
import pickle
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")        # everything comes from the downloaded files
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("USE_HUB_KERNELS", "NO")
os.environ.setdefault("COQUI_TOS_AGREED", "1")      # the user saw the license before downloading the files

LANGS = {"ko": "ko", "en": "en", "ja": "ja", "zh": "zh-cn"}
MAX_WAV_SEC = 11.6   # longest clip the GPT is trained on (255995 samples at 22050Hz)


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def fail(msg):
    emit(type="error", message=msg)
    sys.exit(1)


def files():
    d = Path(os.environ.get("XTTS_FILES") or "")
    need = ["config.json", "model.pth", "vocab.json", "dvae.pth", "mel_stats.pth"]
    miss = [n for n in need if not (d / n).is_file()]
    if miss:
        fail("XTTS v2 모델 파일이 없습니다: " + ", ".join(miss) + ". 설정 → 곧 연결할 모델에서 받아 주세요.")
    return d


def safe_loading():
    """The library rewrites the official model.pth in place the first time it reads it (it swaps a
    pickled config object for a dict). The downloaded files must stay as they are, so read without
    saving: the same weights_only loading, the same result."""
    import torch
    from trainer.io import load_fsspec
    from TTS.tts.models import xtts as X

    def _load_checkpoint(self, model_path):
        try:
            ck = load_fsspec(model_path, map_location=torch.device("cpu"))
        except pickle.UnpicklingError:
            with X._legacy_safe_globals():
                ck = torch.load(model_path, map_location=torch.device("cpu"), weights_only=True)
        return ck["model"]

    X.Xtts._load_checkpoint = _load_checkpoint


def load_config(d):
    from TTS.tts.configs.xtts_config import XttsConfig
    cfg = XttsConfig()
    cfg.load_json(str(d / "config.json"))
    return cfg


def gpt_state(path):
    """A checkpoint the training worker saved: only the GPT part, as safetensors."""
    from safetensors.torch import load_file
    return load_file(str(path))


def put_gpt(gpt, state):
    """Load saved GPT weights into a model (training or speaking). The speaking copy wraps the same
    layers (gpt_inference), so only keys outside it must match."""
    missing, unexpected = gpt.load_state_dict(state, strict=False)
    missing = [k for k in missing if not k.startswith("gpt_inference.")]
    if missing or unexpected:
        raise RuntimeError(f"체크포인트가 이 모델과 맞지 않습니다 (빠짐 {len(missing)}, 남음 {len(unexpected)})")
