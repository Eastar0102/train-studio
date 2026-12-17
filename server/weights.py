"""Open user-supplied weight files safely and guess which TTS model they belong to.

Pickle-based files (.pth .ckpt .pt .bin) can run code when loaded the normal way,
so they are only ever opened with torch.load(weights_only=True), which refuses
anything that is not plain tensors and containers. .safetensors are read by
header only.
"""
from pathlib import Path

# (engine id, label, key fragments that must all appear somewhere)
SIGNATURES = [
    ("gpt_sovits", "GPT-SoVITS (SoVITS 부분)", ["enc_p.", "dec.", "ssl_proj"]),
    ("gpt_sovits", "GPT-SoVITS (GPT 부분)", ["ar_text_embedding", "ar_audio_embedding"]),
    ("f5_tts", "F5-TTS", ["transformer.", "text_embed", "time_embed"]),
    ("xtts", "XTTS v2", ["gpt.gpt", "hifigan_decoder"]),
    ("xtts", "XTTS v2 (GPT 부분)", ["gpt.gpt.h."]),
    ("cosyvoice2", "CosyVoice 2", ["llm.model", "speech_embedding"]),
    ("cosyvoice2", "CosyVoice 2 (flow 부분)", ["decoder.estimator", "encoder"]),
]


class UnsafeFile(Exception):
    pass


def _flatten(obj, prefix="", out=None, depth=0):
    import torch
    out = {} if out is None else out
    if depth > 6:
        return out
    if isinstance(obj, torch.Tensor):
        out[prefix.rstrip(".")] = tuple(obj.shape)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(v, f"{prefix}{k}.", out, depth + 1)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj[:64]):
            _flatten(v, f"{prefix}{i}.", out, depth + 1)
    return out


def read_shapes(path):
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".safetensors":
        from safetensors import safe_open
        with safe_open(str(path), framework="pt") as f:
            return {k: tuple(f.get_slice(k).get_shape()) for k in f.keys()}, "safetensors"
    import torch
    try:
        obj = torch.load(str(path), map_location="cpu", weights_only=True, mmap=True)
    except RuntimeError:  # mmap needs the new zip format; old files load without it
        try:
            obj = torch.load(str(path), map_location="cpu", weights_only=True)
        except Exception as e:
            raise UnsafeFile(str(e)) from e
    except Exception as e:
        raise UnsafeFile(str(e)) from e
    return _flatten(obj), "pickle(weights_only)"


def inspect(path):
    path = Path(path)
    try:
        shapes, fmt = read_shapes(path)
    except UnsafeFile as e:
        return {
            "ok": False, "file": path.name,
            "message": "이 파일은 안전하게 열 수 없습니다. 숫자(가중치)만이 아니라 실행 코드가 들어 있을 수 있습니다. "
                       ".safetensors로 변환된 파일을 구해 주세요.",
            "detail": str(e)[:300],
        }
    keys = list(shapes)
    joined = "\n".join(keys)
    detected, label = None, None
    for engine, lab, frags in SIGNATURES:
        if all(fr in joined for fr in frags):
            detected, label = engine, lab
            break
    params = 0
    for s in shapes.values():
        n = 1
        for d in s:
            n *= d
        params += n
    return {
        "ok": True, "file": path.name, "format": fmt, "size_mb": round(path.stat().st_size / 1e6, 1),
        "tensors": len(keys), "params_m": round(params / 1e6, 1),
        "detected": detected, "detected_label": label, "sample_keys": keys[:8],
    }
