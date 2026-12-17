"""Worker: a pretend training run that behaves like a real one (stages, checkpoints, ETA).

python -m server.workers.demo_train <model_dir> <manifest.json> <epochs>
"""
import json
import math
import os
import random
import sys
import time
from pathlib import Path


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def main(model_dir, manifest, epochs):
    model_dir, epochs = Path(model_dir), int(epochs)
    clips = json.loads(Path(manifest).read_text(encoding="utf-8"))
    total = sum(c["dur"] for c in clips)
    print(f"학습 문장 {len(clips)}개, {total / 60:.1f}분, 반복 {epochs}회")
    ck_dir = model_dir / "checkpoints"
    ck_dir.mkdir(parents=True, exist_ok=True)
    steps = 200
    opts = json.loads(os.environ.get("STUDIO_TRAIN_OPTS") or "{}")
    emit(type="info", data={"version": "데모 엔진", "epochs": epochs, "batch": opts.get("batch") or 4, "lr": 0.0001,
                            "changed": sorted(k for k in opts if k != "epochs"),
                            "steps": steps, "gpu_name": "없음 (흉내만 냅니다)"})
    rnd = random.Random(len(clips))
    marks = {50: "25%", 100: "50%", 150: "75%", 200: "최종"}
    # resumed after a stop: report what was saved, then carry on after the last save (like a real trainer)
    start = 1
    for i, name in marks.items():
        p = ck_dir / f"step{i:04d}.json"
        if p.exists():
            emit(type="checkpoint", name=name, pct=round(i / steps * 100), path=str(p))
            start = i + 1
    if start > 1:
        print(f"저장해 둔 {start - 1}단계부터 이어서 합니다.")
    for i in range(start, steps + 1):
        time.sleep(float(os.environ.get("STUDIO_DEMO_STEP") or (0.005 if os.environ.get("STUDIO_DEMO_FAST") else 0.15)))   # fast mode for automated tests
        pct = i / steps * 100
        stage = "데이터 준비" if pct <= 10 else "음색 익히기" if pct <= 80 else "발음 다듬기"
        loss = 2.4 * (0.985 ** i) + 0.3
        if pct > 10:  # curves only once "training" starts, like a real run
            acc = 0.25 + 0.6 * (1 - math.exp(-i / 70))
            emit(type="metric", x=i, values={"loss": round(loss * (1 + rnd.uniform(-0.08, 0.08)), 4),
                                             "acc": round(min(0.99, acc + rnd.uniform(-0.03, 0.03)), 4)})
        if i % 10 == 0:
            print(f"step {i}/{steps}  loss {loss:.3f}")
        emit(type="progress", pct=pct, stage=stage)
        if i in marks:
            p = ck_dir / f"step{i:04d}.json"
            p.write_text(json.dumps({"step": i, "quality": i / steps, "loss": loss}), encoding="utf-8")
            emit(type="checkpoint", name=marks[i], pct=round(pct), path=str(p))
    emit(type="result", data={"steps": steps, "final_loss": round(loss, 3)})


if __name__ == "__main__":
    main(*sys.argv[1:4])
