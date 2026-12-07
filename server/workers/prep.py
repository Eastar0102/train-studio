"""Worker: cut a dataset's recordings into sentences and transcribe them.

python -m server.workers.prep <dataset_id>
"""
import json
import sys
import time

import numpy as np
import soundfile as sf

from server import config
from server.audio import quality_flags, to_wav
from server.store import read_json, write_json


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def load_whisper(name):
    from faster_whisper import WhisperModel
    try:
        import torch
        if torch.cuda.is_available():
            return WhisperModel(name, device="cuda", compute_type="float16"), "GPU"
    except Exception as e:
        print(f"GPU로 받아쓰기 모델을 못 올려서 CPU로 해요: {e}")
    return WhisperModel(name, device="cpu", compute_type="int8"), "CPU"


def main(ds_id):
    settings = config.load_settings()
    ds_dir = config.DATASETS / ds_id
    meta = read_json(ds_dir / "dataset.json")
    if not meta:
        emit(type="error", message="데이터셋을 찾을 수 없어요.")
        sys.exit(1)
    raw_files = [f for f in meta["files"]]
    total_sec = sum(f["dur"] for f in raw_files) or 1.0
    work = ds_dir / "work"
    clips_dir = ds_dir / "clips"
    work.mkdir(exist_ok=True)
    clips_dir.mkdir(exist_ok=True)
    for old in clips_dir.glob("*.wav"):
        old.unlink()

    emit(type="progress", pct=1, stage="받아쓰기 모델 준비")
    model, where = load_whisper(settings["whisper_model"])
    print(f"받아쓰기 모델: {settings['whisper_model']} ({where})")

    clips, done_sec = [], 0.0
    for fi, f in enumerate(raw_files):
        src = ds_dir / "raw" / f["name"]
        wav = work / f"{fi:03d}.wav"
        emit(type="progress", pct=2 + 96 * done_sec / total_sec, stage=f"소리 변환: {f['name']}")
        to_wav(src, wav)
        y, sr = sf.read(str(wav), dtype="float32")
        # Hand Whisper decoded 16 kHz samples instead of a path, so it never goes through
        # PyAV (whose API changes have broken faster-whisper's own decoder before).
        wav16 = work / f"{fi:03d}_16k.wav"
        to_wav(src, wav16, sr=16000)
        y16, _ = sf.read(str(wav16), dtype="float32")
        segments, _ = model.transcribe(
            y16, language=settings.get("language") or None, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400}, beam_size=5,
            condition_on_previous_text=False,
        )
        stem = f["name"].rsplit(".", 1)[0]
        for seg in segments:
            text = seg.text.strip()
            a = max(0, int((seg.start - 0.08) * sr))
            b = min(len(y), int((seg.end + 0.12) * sr))
            piece = y[a:b]
            flags, snr = quality_flags(piece, sr)
            if seg.avg_logprob < -0.9 or seg.no_speech_prob > 0.5 or not text:
                flags.append("check")
            cid = f"{fi:03d}-{len(clips):05d}"
            sf.write(str(clips_dir / f"{cid}.wav"), piece, sr, subtype="PCM_16")
            clips.append({
                "id": cid, "src": f["name"], "label": f"{stem} · {len(clips) + 1:03d}",
                "start": round(seg.start, 2), "end": round(seg.end, 2), "dur": round(len(piece) / sr, 2),
                "text": text, "flags": flags, "snr": round(snr, 1), "score": round(seg.avg_logprob, 3),
                "include": not any(x in flags for x in ("short", "long", "noise", "clip", "empty")),
            })
            emit(type="progress", pct=2 + 96 * (done_sec + seg.end) / total_sec,
                 stage=f"자르고 받아쓰는 중: {f['name']} ({len(clips)}문장)")
        done_sec += f["dur"]

    write_json(ds_dir / "clips.json", clips)
    meta = read_json(ds_dir / "dataset.json")  # may have changed (name edits) while we ran
    meta.update(status="prepared", prepared_at=time.time(), clip_count=len(clips),
                used_sec=round(sum(c["dur"] for c in clips if c["include"]), 1))
    write_json(ds_dir / "dataset.json", meta)
    for p in work.glob("*.wav"):
        p.unlink()
    warn = sum(1 for c in clips if c["flags"])
    emit(type="result", data={"clips": len(clips), "warn": warn})
    emit(type="progress", pct=100, stage="정리 완료")


if __name__ == "__main__":
    main(sys.argv[1])
