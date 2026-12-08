"""Transcribe with the base model or a trained one (faster-whisper, inside the app's own process).

One model stays loaded between requests. It is let go before a job starts, so training and
data preparation get the whole GPU; while a job runs, transcription falls back to the CPU.
"""
import threading
import time
from pathlib import Path

from . import config

_lock = threading.Lock()
_cur = {"key": None, "model": None}


def release():
    with _lock:
        _cur.update(key=None, model=None)
    try:
        import gc
        gc.collect()
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def open_model(path, device, compute_type):
    """faster-whisper model from its folder or hub id. A model downloaded before opens without asking
    the internet (the hub limits how often it is asked); only the first time downloads it."""
    from faster_whisper import WhisperModel
    try:
        return WhisperModel(str(path), device=device, compute_type=compute_type, local_files_only=True)
    except Exception:
        if Path(str(path)).is_dir():
            raise
        return WhisperModel(str(path), device=device, compute_type=compute_type)


def _load(path, gpu):
    key = (str(path), gpu)
    if _cur["key"] != key:
        _cur.update(key=None, model=None)
        if gpu:
            try:
                _cur["model"] = open_model(path, "cuda", "float16")
            except Exception:
                gpu = False
        if not gpu:
            _cur["model"] = open_model(path, "cpu", "int8")
        _cur["key"] = (str(path), gpu)
    return _cur["model"], _cur["key"][1]


def model_path(m):
    """Folder a trained STT model is read from, or None while it has none."""
    p = Path(config.MODELS) / m["id"] / "ct2"
    return p if (p / "model.bin").exists() else None


def transcribe(src, path=None, gpu=True, language=None, hotwords=None):
    """src: an audio file. path: model folder or hub id (None = the studio's base model)."""
    import soundfile as sf
    from .audio import to_wav
    s = config.load_settings()
    path = path or s["whisper_model"]
    wav = Path(src).with_suffix(".16k.wav")
    to_wav(src, wav, sr=16000)   # decoded here, not by PyAV inside faster-whisper (see workers/prep.py)
    try:
        y, _ = sf.read(str(wav), dtype="float32")
    finally:
        wav.unlink(missing_ok=True)
    t0 = time.time()
    with _lock:
        model, on_gpu = _load(path, gpu)
        segs, info = model.transcribe(y, language=language or s.get("language") or None, beam_size=5,
                                      vad_filter=True, condition_on_previous_text=False,
                                      hotwords=(hotwords or "").strip() or None)
        segs = [{"start": round(x.start, 2), "end": round(x.end, 2), "text": x.text.strip()} for x in segs]
    return {"text": " ".join(x["text"] for x in segs if x["text"]).strip(), "segments": segs,
            "sec": round(len(y) / 16000, 1), "took": round(time.time() - t0, 1), "device": "GPU" if on_gpu else "CPU",
            "language": info.language}
