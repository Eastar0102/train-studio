"""The line protocol every speaking worker uses (see docs/ENGINES.md ④). Standard library only, so it
runs inside any model's own environment.

  stdin : {"id": 1, "text": "...", "lang": "ko", "ref": ["a.wav"], "ref_text": "...", "ckpt": null, "out": "x.wav", "speed": 1.0}
  stdout: @@{"id": 1, "ok": true, ...}   or   @@{"id": 1, "ok": false, "error": "..."}
Every other line is the library's own log; the app keeps the last ones for error messages.
"""
import json
import os
import sys
import traceback

for k, v in {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "USE_HUB_KERNELS": "NO"}.items():
    os.environ.setdefault(k, v)   # every file comes from the model's download, nothing from the internet


def reply(**r):
    print("@@" + json.dumps(r, ensure_ascii=False), flush=True)


def files(env, need):
    """The model's downloaded folder (from the env var the engine sets), with the files it must have."""
    from pathlib import Path
    d = Path(os.environ.get(env) or "")
    miss = [n for n in need if not (d / n).exists()]
    if miss:
        reply(id=0, ok=False, error="모델 파일이 없습니다: " + ", ".join(miss) + ". 모델 받기에서 다시 받아 주세요.")
        sys.exit(1)
    return d


def serve(load, speak):
    """load() -> (state, device label); speak(state, request) -> dict merged into the answer."""
    try:
        state, device = load()
    except Exception as e:
        traceback.print_exc()
        reply(id=0, ok=False, error=f"모델을 불러오지 못했습니다: {e}"[:300])
        sys.exit(1)
    reply(id=0, ok=True, ready=True, device=device)
    for line in sys.stdin:
        if not line.strip():
            continue
        req = {}
        try:
            req = json.loads(line)
            reply(id=req.get("id"), ok=True, device=device, **(speak(state, req) or {}))
        except Exception as e:
            traceback.print_exc()
            reply(id=req.get("id"), ok=False, error=str(e)[:300])
