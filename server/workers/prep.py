"""Worker: cut a dataset's recordings into sentences and transcribe them.

python -m server.workers.prep <dataset_id>
"""
import json
import os
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
import soundfile as sf

from server import config
from server.audio import quality_flags, to_wav
from server.store import read_json, write_json


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def load_whisper(name):
    from server.stt import open_model
    try:
        import torch
        if torch.cuda.is_available():
            return open_model(name, "cuda", "float16"), "GPU"
    except Exception as e:
        print(f"GPU로 받아쓰기 모델을 못 올려서 CPU로 합니다: {e}")
    return open_model(name, "cpu", "int8"), "CPU"


CLEAN_LABEL = {"vocals": "목소리만 남기는 중", "dereverb": "울림 줄이는 중"}


def clean_all(ds_dir, raw_files, steps, total_sec):
    """Run the recording cleanup on every file (kept in clean/, so preparing again does not redo it)."""
    root, py = os.environ["GSV_ROOT"], os.environ["GSV_PYTHON"]
    script = str(Path(__file__).with_name("uvr_clean.py"))
    out_dir = ds_dir / "clean"
    out_dir.mkdir(exist_ok=True)
    tag = "-".join(steps)
    print(f"녹음 다듬기: {', '.join(steps)}", flush=True)
    done, out = 0.0, {}
    for f in raw_files:
        dst = out_dir / f"{f['name']}.{tag}.wav"
        label = f"녹음 다듬기 ({' → '.join(CLEAN_LABEL[s] for s in steps)}): {f['name']}"
        emit(type="progress", pct=1 + 38 * done / total_sec, stage=label)
        if not dst.exists():
            # the models read 44.1 kHz; one mono wav the script reads five minutes at a time
            src = out_dir / f"{f['name']}.in.wav"
            part = out_dir / f"{f['name']}.{tag}.part.wav"
            to_wav(ds_dir / "raw" / f["name"], src, 44100)
            p = subprocess.Popen([py, "-s", script, root, str(src), str(part), ",".join(steps)],
                                 cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            tail = deque(maxlen=40)
            for line in p.stdout:              # text mode splits tqdm's \r updates into lines too
                line = line.strip()
                if line.startswith("@@PART "):
                    k, n = map(int, line.split()[1:3])
                    emit(type="progress", pct=1 + 38 * (done + f["dur"] * k / n) / total_sec, stage=f"{label} · {k}/{n}")
                elif line and "Processing" not in line:
                    tail.append(line)
            p.wait()
            src.unlink(missing_ok=True)
            text = "\n".join(tail)
            print(text[-1500:], flush=True)
            if p.returncode != 0 or not part.exists():
                part.unlink(missing_ok=True)
                low = text.lower()
                emit(type="error", message="그래픽카드 메모리가 부족해서 녹음을 다듬지 못했습니다. 다른 프로그램을 닫고 다시 해 보세요."
                     if "out of memory" in low else
                     f"‘{f['name']}’ 녹음을 다듬지 못했습니다. ‘다듬기 없이’ 다시 정리하거나 아래 기록을 확인해 주세요.")
                sys.exit(1)
            part.replace(dst)                  # only a finished file counts as done
        out[f["name"]] = dst
        done += f["dur"]
    return out


def main(ds_id):
    settings = config.load_settings()
    ds_dir = config.DATASETS / ds_id
    meta = read_json(ds_dir / "dataset.json")
    if not meta:
        emit(type="error", message="데이터셋을 찾을 수 없습니다.")
        sys.exit(1)
    raw_files = [f for f in meta["files"]]
    total_sec = sum(f["dur"] for f in raw_files) or 1.0
    work = ds_dir / "work"
    clips_dir = ds_dir / "clips"
    work.mkdir(exist_ok=True)
    clips_dir.mkdir(exist_ok=True)
    for old in clips_dir.glob("*.wav"):
        old.unlink()

    steps = [x for x in os.environ.get("STUDIO_CLEAN", "").split(",") if x]
    sources = clean_all(ds_dir, raw_files, steps, total_sec) if steps else {}
    lo = 40 if steps else 2       # with cleanup, cutting and transcribing take the rest of the bar

    emit(type="progress", pct=lo - 1, stage="받아쓰기 모델 준비")
    model, where = load_whisper(settings["whisper_model"])
    print(f"받아쓰기 모델: {settings['whisper_model']} ({where})")

    clips, done_sec = [], 0.0
    for fi, f in enumerate(raw_files):
        src = sources.get(f["name"]) or ds_dir / "raw" / f["name"]
        wav = work / f"{fi:03d}.wav"
        emit(type="progress", pct=lo + (98 - lo) * done_sec / total_sec, stage=f"소리 변환: {f['name']}")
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
            emit(type="progress", pct=lo + (98 - lo) * (done_sec + seg.end) / total_sec,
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
