"""Paths and user settings."""
import copy
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("STUDIO_HOME", ROOT / "data"))
DATASETS = HOME / "datasets"
MODELS = HOME / "models"
JOBS = HOME / "jobs"
OUTPUTS = HOME / "outputs"
LLM_DATA = HOME / "llm_data"     # conversations and question-answer sheets for the LLM tab
for _d in (DATASETS, MODELS, JOBS, OUTPUTS, LLM_DATA):
    _d.mkdir(parents=True, exist_ok=True)

SETTINGS_FILE = HOME / "settings.json"
DEFAULTS = {
    # faster-whisper model used to cut and transcribe recordings
    "whisper_model": "deepdml/faster-whisper-large-v3-turbo-ct2",
    "language": "ko",
    "engines": {
        # folder of a GPT-SoVITS install (the one that contains api_v2.py)
        "gpt_sovits": {"path": ""},
    },
}

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".wma", ".opus"}
WEIGHT_EXT = {".safetensors", ".pth", ".ckpt", ".pt", ".bin"}
CONFIG_EXT = {".json", ".yaml", ".yml"}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_settings():
    try:
        user = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        user = {}
    return _merge(DEFAULTS, user)


def save_ui(prefs):
    """What the window remembers between launches (last page, chosen models, 고급 설정). Replaced whole, not
    merged, so a setting put back to automatic is really gone. Kept here and not in the browser's storage:
    the window starts in private mode and its port can change, so that storage does not last."""
    s = load_settings()
    s["ui"] = prefs if isinstance(prefs, dict) else {}
    SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s["ui"]


def save_settings(patch):
    s = _merge(load_settings(), patch)
    SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    return s
