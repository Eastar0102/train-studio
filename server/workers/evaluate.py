"""Worker: score every checkpoint of a trained model on sentences it never saw.

python -m server.workers.evaluate <model_id>
env: STUDIO_URL (the running app, which does the speaking), GSV_ROOT / GSV_PYTHON (optional,
for voice similarity with GPT-SoVITS's speaker model)

For each checkpoint (and the untrained base) it reads a few test sentences, then measures
- clarity: Whisper transcribes the audio; character error rate against the sentence
- likeness: how close the voice is to the training clips (speaker embedding cosine)
Writes <model>/evaluation.json; the app turns it into a recommendation.
"""
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import requests
import soundfile as sf

from server import config
from server.audio import to_wav
from server.store import read_json, write_json

SENTENCES = {
    "ko": ["오늘 저녁에는 친구들과 함께 맛있는 음식을 먹으러 갈 것입니다.",
           "이 문장은 학습한 목소리가 얼마나 또렷하게 읽는지 확인하려고 만들었습니다.",
           "창문을 열어 두면 시원한 바람이 방 안으로 들어옵니다."],
    "en": ["We are going out for dinner with some friends this evening.",
           "This sentence checks how clearly the trained voice can read.",
           "If you open the window, a cool breeze comes into the room."],
    "ja": ["今日の夕方は友達と一緒に美味しいものを食べに行きます。",
           "この文章は学習した声がどれだけはっきり読めるかを確かめるためのものです。",
           "窓を開けておくと涼しい風が部屋に入ってきます。"],
    "zh": ["今天晚上我要和朋友们一起去吃好吃的东西。",
           "这句话是用来检查训练后的声音读得是否清楚的。",
           "打开窗户的话，凉爽的风就会吹进房间里。"],
}


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    return re.sub(r"[\W_]+", "", s)


def cer(ref, hyp):
    a, b = norm(ref), norm(hyp)
    if not a:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return min(1.0, prev[-1] / len(a))


def main(mid):
    url = os.environ["STUDIO_URL"].rstrip("/")
    d = config.MODELS / mid
    model = read_json(d / "model.json")
    settings = config.load_settings()
    lang = settings.get("language", "ko")
    texts = SENTENCES.get(lang, SENTENCES["en"])
    cks = [c["name"] for c in model.get("checkpoints", [])]
    if not cks:
        emit(type="error", message="점검할 중간 결과가 없습니다.")
        sys.exit(1)
    names = ["base"] + cks
    out_dir = d / "eval"
    out_dir.mkdir(exist_ok=True)
    for old in out_dir.glob("*.wav"):
        old.unlink()

    demo = model["engine"] == "demo"
    total = len(names) * len(texts)
    rows, n = [], 0
    for ci, name in enumerate(names):
        row = {"name": name, "files": [], "texts": []}
        for si, text in enumerate(texts):
            n += 1
            emit(type="progress", pct=2 + 60 * n / total, stage=f"읽어 보는 중: {'학습 전' if name == 'base' else name}")
            r = requests.post(f"{url}/api/models/{mid}/speak", json={"text": text, "checkpoint": name,
                                                                      "eval_name": f"{ci:02d}_{si}"}, timeout=600)
            if not r.ok:
                emit(type="error", message=f"{name}: 목소리를 만들지 못했습니다 ({r.json().get('detail', r.status_code)})")
                sys.exit(1)
            row["files"].append(r.json()["path"])
            row["texts"].append(text)
            if demo:
                row["quality"] = r.json().get("quality")
        rows.append(row)

    if demo:  # the demo engine makes noise, not speech: score from its pretend quality instead
        for row in rows:
            q = row.get("quality") or 0.5
            row.update(cer=round(max(0.0, 0.9 - q) * 0.6, 4), sim=round(0.35 + 0.5 * q, 4), heard=[])
    else:
        emit(type="progress", pct=64, stage="받아쓰기로 발음 확인")
        from server.workers.prep import load_whisper
        wm, _ = load_whisper(settings["whisper_model"])
        tmp = out_dir / "_16k.wav"
        for row in rows:
            errs, heard = [], []
            for f, text in zip(row["files"], row["texts"]):
                to_wav(f, tmp, sr=16000)
                y, _ = sf.read(str(tmp), dtype="float32")
                segs, _ = wm.transcribe(y, language=lang, beam_size=5, condition_on_previous_text=False)
                h = "".join(s.text for s in segs).strip()
                heard.append(h)
                errs.append(cer(text, h))
            row["cer"], row["heard"] = round(sum(errs) / len(errs), 4), heard
        tmp.unlink(missing_ok=True)
        del wm

        emit(type="progress", pct=80, stage="목소리 닮은 정도 확인")
        gsv_root, gsv_py = os.environ.get("GSV_ROOT"), os.environ.get("GSV_PYTHON")
        refs = [c["path"] for c in sorted(read_json(d / "train_clips.json", []),
                                          key=lambda c: (bool(c.get("flags")), -c.get("snr", 0)))
                if Path(c["path"]).exists()][:8]
        if not refs and (model.get("ref") or {}).get("path"):   # training data was deleted: the kept reference clip
            refs = [model["ref"]["path"]]
        if gsv_root and gsv_py and refs:
            job = out_dir / "_sim.json"
            job.write_text(json.dumps({"refs": refs, "items": [f for r in rows for f in r["files"]]}), encoding="utf-8")
            p = subprocess.run([gsv_py, "-s", str(Path(__file__).with_name("gsv_similarity.py")), str(job)],
                               cwd=gsv_root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            sims = {}
            for line in p.stdout.splitlines():
                if line.startswith("@@"):
                    sims = json.loads(line[2:]).get("data", {})
            if not sims:
                print("목소리 비교를 하지 못했습니다:\n" + (p.stdout + p.stderr)[-1500:], flush=True)
            for row in rows:
                vals = [sims[f] for f in row["files"] if f in sims]
                row["sim"] = round(sum(vals) / len(vals), 4) if vals else None
            job.unlink(missing_ok=True)
        else:
            for row in rows:
                row["sim"] = None

    for row in rows:
        print(f"{row['name']}: 발음 오류 {row['cer'] * 100:.1f}%"
              + (f", 닮은 정도 {row['sim']:.3f}" if row.get("sim") is not None else ""), flush=True)
    result = {"created": time.time(), "lang": lang, "sentences": texts, "rows": rows}
    write_json(d / "evaluation.json", result)
    emit(type="result", data={"rows": len(rows)})
    emit(type="progress", pct=100, stage="점검 완료")


if __name__ == "__main__":
    main(sys.argv[1])
