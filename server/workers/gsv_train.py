"""Worker: fine-tune GPT-SoVITS (v2Pro) on the clips chosen in the app.

python -m server.workers.gsv_train <model_dir> <train_clips.json> <epochs>
env: GSV_ROOT (GPT-SoVITS install folder), GSV_PYTHON (its python), STUDIO_LANG,
     STUDIO_TRAIN_OPTS (JSON of the settings the user changed; see GPTSoVITS.train_options)

Runs the same steps as the GPT-SoVITS web UI (1A text, 1B hubert + speaker vector,
1C semantic tokens, SoVITS training, GPT training), but every output goes into
<model_dir>, never into the GPT-SoVITS folder.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import yaml

VERSION = "v2Pro"
PRE_S2G = "GPT_SoVITS/pretrained_models/v2Pro/s2Gv2Pro.pth"
PRE_S2D = "GPT_SoVITS/pretrained_models/v2Pro/s2Dv2Pro.pth"
PRE_S1 = "GPT_SoVITS/pretrained_models/s1v3.ckpt"
BERT = "GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large"
HUBERT = "GPT_SoVITS/pretrained_models/chinese-hubert-base"
SV = "GPT_SoVITS/pretrained_models/sv/pretrained_eres2netv2w24s4ep4.ckpt"
EXP = "studio"


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def fail(msg):
    emit(type="error", message=msg)
    sys.exit(1)


# PyTorch keeps freed GPU memory for reuse. With clips of different lengths that cache keeps growing, and
# once it passes the card's real memory Windows quietly moves the rest into system RAM: nothing fails,
# every step just gets many times slower. Hand cached memory back before the card is full instead.
ALLOC_CONF = "garbage_collection_threshold:0.75,max_split_size_mb:256"


class Runner:
    def __init__(self, root, py, env):
        self.root, self.py, self.env = root, py, env
        self.note = ""   # shown after the stage name, e.g. a warning that training slowed down

    def run(self, script, extra_env=None, args=(), lo=0, hi=100, stage="", watch=None, on_line=None):
        """Run one GPT-SoVITS script; map its progress (0..1 from watch) onto lo..hi."""
        emit(type="progress", pct=lo, stage=stage)
        env = dict(self.env, **(extra_env or {}))
        env.setdefault("PYTORCH_CUDA_ALLOC_CONF", ALLOC_CONF)
        self.note = ""
        cmd = [self.py, "-s", script, *args]
        print("$ " + " ".join(cmd), flush=True)
        p = subprocess.Popen(
            cmd, cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        stop = threading.Event()

        def ticker():
            last = -1
            while not stop.wait(1.0):
                if watch:
                    f = max(0.0, min(1.0, watch()))
                    pct = lo + (hi - lo) * f
                    if abs(pct - last) >= 0.1 or self.note:
                        emit(type="progress", pct=round(pct, 2), stage=stage + self.note)
                        last = pct

        t = threading.Thread(target=ticker, daemon=True)
        t.start()
        tail = []
        for line in p.stdout:
            line = line.rstrip()
            if not line or "\r" in line:
                continue
            tail = (tail + [line])[-20:]
            if on_line and on_line(line):   # handler consumed it (e.g. a progress-bar redraw)
                continue
            print(line, flush=True)
        code = p.wait()
        stop.set()
        if code != 0:
            joined = "\n".join(tail)
            if "out of memory" in joined.lower():
                fail("그래픽카드 메모리가 부족합니다. 다른 프로그램을 닫거나 고급 설정에서 반복 횟수를 줄여 보세요.")
            fail(f"{stage} 단계에서 멈췄습니다. '자세한 기록 보기'에서 원인을 확인해 주세요.")
        emit(type="progress", pct=hi, stage=stage)


class GptWatch:
    """Reads GPT-SoVITS's GPT trainer output (lightning progress bars): per-epoch loss and accuracy lines,
    charts, how far into the stage it is, and a warning when epochs suddenly take much longer, which on a
    full graphics card means memory has spilled into system RAM."""
    SLOW, SLOW_MIN_SEC = 3, 120

    def __init__(self, runner, epochs, clock=time.time):
        self.r, self.epochs, self.clock = runner, epochs, clock
        self.epoch, self.pos, self.key, self.vals = 0, 0.0, None, []
        self.began, self.times, self.warned = None, [], False

    def _report(self):
        v = self.vals
        print(f"GPT {self.epoch + 1}/{self.epochs}회: 오차 {sum(x[0] for x in v) / len(v):.1f}, "
              f"정확도 {100 * sum(x[1] for x in v) / len(v):.1f}%", flush=True)
        self.vals = []

    def line(self, line):
        m = re.search(r"Epoch (\d+):\s+\d+%.*?\|\s*(\d+)/(\d+)", line)
        if not m:
            return False
        e, i, per = int(m.group(1)), int(m.group(2)), int(m.group(3))
        now = self.clock()
        if e > self.epoch:                       # lightning counts from 0: a new epoch began
            if self.began is not None:
                self.times.append(now - self.began)
                t = self.times
                if len(t) >= 2 and t[-1] > self.SLOW * min(t) and t[-1] > self.SLOW_MIN_SEC and not self.warned:
                    self.warned = True
                    self.r.note = " · 그래픽카드 메모리가 꽉 차서 느려졌습니다"
                    print(f"GPT 한 회가 {min(t) / 60:.1f}분에서 {t[-1] / 60:.1f}분으로 느려졌습니다. 그래픽카드 메모리가 꽉 차서 "
                          "일부를 시스템 메모리로 옮겨 쓰는 것 같습니다. 다른 프로그램을 닫거나, 지금까지 저장된 중간 결과를 써 보세요.",
                          flush=True)
            if self.vals:
                self._report()
        if self.began is None or e > self.epoch:
            self.began = now
        self.epoch = max(self.epoch, e)
        self.pos = max(self.pos, e + i / max(1, per))   # the bar moves within an epoch too
        loss = re.search(r"total_loss_step=([\d.e+-]+)", line)
        acc = re.search(r"top_3_acc_step=([\d.e+-]+)", line)
        if loss and acc and (e, i) != self.key:
            self.key = (e, i)
            lv, av = float(loss.group(1)), float(acc.group(1))
            self.vals.append((lv, av))
            emit(type="metric", x=e * per + i, values={"gpt_loss": round(lv, 2), "gpt_acc": round(av, 4)})
        return True   # progress-bar redraws would flood the log

    def finish(self):
        if self.vals:
            self._report()


def free_vram_gb():
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.mem_get_info()[0] / 1024 ** 3
    except Exception:
        pass
    return 0.0


def gpu_name():
    try:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.get_device_name(0)
    except Exception:
        pass
    return "CPU"


def plan(opts, epochs, n_clips, vram_gb):
    """Turn the user's settings (empty = automatic) into the numbers both trainers need."""
    s2_epochs = max(1, int(opts.get("epochs") or epochs))
    s1_epochs = opts.get("epochs_gpt")
    s1_epochs = max(2, round(s2_epochs * 15 / 8)) if s1_epochs is None else max(0, int(s1_epochs))
    # both trainers only write weights on multiples of save_every, so round the
    # epoch counts to a multiple: the last epoch is then always saved
    s2_every = max(1, s2_epochs // min(s2_epochs, int(opts.get("saves_sovits") or 2)))
    s2_epochs = s2_every * (s2_epochs // s2_every)
    s1_every = 0
    if s1_epochs:
        s1_every = max(1, s1_epochs // min(s1_epochs, int(opts.get("saves_gpt") or 3)))
        s1_epochs = s1_every * (s1_epochs // s1_every)
    batch = int(opts["batch"]) if opts.get("batch") else max(1, min(8, int(vram_gb // 2)))
    # each SoVITS log also draws spectrogram images, so log only a few times per epoch.
    # The bucket sampler makes ~3x more (smaller) batches than clips/batch suggests.
    s2_log_every = max(2, min(100, 3 * -(-n_clips // batch) // 6))
    return {"s2_epochs": s2_epochs, "s1_epochs": s1_epochs, "s2_every": s2_every, "s1_every": s1_every,
            "batch": batch, "fp16": opts.get("fp16", True) is not False,
            "seed": int(opts["seed"]) if opts.get("seed") is not None else None, "s2_log_every": s2_log_every}


def sovits_config(base, p, opts, exp, sov_dir, start_s2g, pre_s2d=PRE_S2D):
    """GPT-SoVITS's own s2 config (a dict) with our paths and the user's settings on top."""
    s2 = json.loads(json.dumps(base))
    s2["train"].update(batch_size=p["batch"], epochs=p["s2_epochs"], text_low_lr_rate=0.4, pretrained_s2G=start_s2g,
                       log_interval=p["s2_log_every"], pretrained_s2D=pre_s2d, if_save_latest=True,
                       if_save_every_weights=True, save_every_epoch=p["s2_every"], gpu_numbers="0",
                       grad_ckpt=False, lora_rank="32", fp16_run=p["fp16"])
    for k, ck in (("lr_sovits", "learning_rate"), ("text_low_lr_rate", "text_low_lr_rate"), ("seed", "seed")):
        if opts.get(k) is not None:
            s2["train"][ck] = opts[k]
    s2["model"]["version"] = VERSION
    s2["data"]["exp_dir"] = s2["s2_ckpt_dir"] = str(exp)
    s2["save_weight_dir"] = str(sov_dir)
    s2["name"], s2["version"] = EXP, VERSION
    return s2


def gpt_config(base, p, opts, exp, gpt_dir, start_s1):
    """GPT-SoVITS's own s1 config (a dict) with our paths and the user's settings on top."""
    s1 = json.loads(json.dumps(base))
    s1["train"].update(batch_size=p["batch"], epochs=p["s1_epochs"], save_every_n_epoch=p["s1_every"],
                       if_save_every_weights=True, if_save_latest=True, if_dpo=False,
                       half_weights_save_dir=str(gpt_dir), exp_name=EXP,
                       precision="16-mixed" if p["fp16"] else "32")
    if p["seed"] is not None:
        s1["train"]["seed"] = p["seed"]
    if opts.get("lr_gpt") is not None:
        s1["optimizer"]["lr"] = opts["lr_gpt"]
    s1["pretrained_s1"] = str(start_s1)
    s1["train_semantic_path"] = str(exp / "6-name2semantic.tsv")
    s1["train_phoneme_path"] = str(exp / "2-name2text.txt")
    s1["output_dir"] = str(exp / f"logs_s1_{VERSION}")
    return s1


def main(model_dir, manifest, epochs):
    root = Path(os.environ["GSV_ROOT"]).resolve()
    py = os.environ["GSV_PYTHON"]
    lang = os.environ.get("STUDIO_LANG", "ko")
    model_dir = Path(model_dir).resolve()
    clips = json.loads(Path(manifest).read_text(encoding="utf-8"))
    if len(clips) < 4:
        fail("학습하려면 문장이 4개 이상 필요합니다. 데이터를 더 넣어 주세요.")

    opts = json.loads(os.environ.get("STUDIO_TRAIN_OPTS") or "{}")
    pl = plan(opts, epochs, len(clips), free_vram_gb())
    s2_epochs, s1_epochs, s2_every, s1_every = pl["s2_epochs"], pl["s1_epochs"], pl["s2_every"], pl["s1_every"]
    batch, fp16, seed = pl["batch"], pl["fp16"], pl["seed"]
    print(f"문장 {len(clips)}개 · SoVITS {s2_epochs}회 · GPT {s1_epochs}회 · batch {batch}"
          + ("" if fp16 else " · fp32") + (f" · seed {seed}" if seed is not None else ""), flush=True)

    work = model_dir / "gsv"
    work.mkdir(parents=True, exist_ok=True)
    start_s2g, start_s1 = PRE_S2G, PRE_S1
    if os.environ.get("GSV_START_SOVITS") and Path(os.environ["GSV_START_SOVITS"]) != root / PRE_S2G:
        # finished SoVITS weights lack the training-only encoder: fill it in from the base model
        start_s2g = str(work / "start_s2G.pth")
        p = subprocess.run([py, "-s", str(Path(__file__).with_name("gsv_start_weights.py")), PRE_S2G,
                            os.environ["GSV_START_SOVITS"], start_s2g], cwd=str(root), capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        print((p.stdout + p.stderr).strip()[-1500:], flush=True)
        if p.returncode != 0:
            fail("이어서 학습할 가중치를 준비하지 못했습니다. '자세한 기록 보기'를 확인해 주세요.")
    if os.environ.get("GSV_START_GPT"):
        start_s1 = os.environ["GSV_START_GPT"]
    emit(type="info", data={
        "version": f"GPT-SoVITS {VERSION}", "base_sovits": Path(os.environ.get("GSV_START_SOVITS") or PRE_S2G).name,
        "base_gpt": Path(start_s1).name,
        "epochs_sovits": s2_epochs, "epochs_gpt": s1_epochs, "batch": batch,
        "save_every_sovits": s2_every, "save_every_gpt": s1_every or None, "lang": lang, "gpu_name": gpu_name(),
        "fp16": fp16, "seed": seed if seed is not None else 1234,
        "changed": sorted(k for k in opts if k != "epochs"),
    })
    wav_dir, exp = work / "wavs", work / "exp"
    sov_dir, gpt_dir = model_dir / "weights" / "sovits", model_dir / "weights" / "gpt"
    ck_dir = model_dir / "checkpoints"
    # the trainers save into these log folders but do not create them themselves
    for d in (wav_dir, exp, exp / f"logs_s2_{VERSION}", exp / f"logs_s1_{VERSION}", sov_dir, gpt_dir, ck_dir):
        d.mkdir(parents=True, exist_ok=True)
    # a resumed run (the app was closed mid-training) reports every saved result again, so start the list over
    for f in ck_dir.glob("*.json"):
        f.unlink()

    # dataset list in GPT-SoVITS format: path|speaker|lang|text
    lines = []
    for i, c in enumerate(clips):
        dst = wav_dir / f"{i:05d}.wav"
        if not dst.exists():
            shutil.copyfile(c["path"], dst)
        text = " ".join(c["text"].replace("|", " ").split())
        if text:
            lines.append(f"{dst}|studio|{lang}|{text}")
    inp_list = work / "train.list"
    inp_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    n = len(lines)

    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", KMP_DUPLICATE_LIB_OK="TRUE",
               version=VERSION, is_half="True", _CUDA_VISIBLE_DEVICES="0", i_part="0", all_parts="1",
               exp_name=EXP, opt_dir=str(exp), inp_text=str(inp_list), inp_wav_dir="", hz="25hz")
    r = Runner(str(root), py, env)
    count = lambda d, pat="*": (lambda: len(list((exp / d).glob(pat))) / n if (exp / d).exists() else 0)

    s2_base = root / f"GPT_SoVITS/configs/s2{VERSION}.json"
    prep_done = exp / "prep.done"   # set once 1A-1C finished: a resumed run skips them
    if prep_done.exists():
        print("이전에 분석해 둔 데이터를 그대로 씁니다.", flush=True)
        emit(type="progress", pct=22, stage="데이터 분석")
    else:
        # ---- 1A: text -> phonemes + BERT features
        r.run("GPT_SoVITS/prepare_datasets/1-get-text.py", {"bert_pretrained_dir": BERT},
              lo=0, hi=5, stage="문장 분석", watch=count("3-bert"))
        part = exp / "2-name2text-0.txt"
        text_lines = part.read_text(encoding="utf-8").strip("\n").split("\n") if part.exists() else []
        if not "".join(text_lines):
            fail("문장을 분석하지 못했습니다. 받아쓴 문장이 비어 있지 않은지 확인해 주세요.")
        (exp / "2-name2text.txt").write_text("\n".join(text_lines) + "\n", encoding="utf-8")
        part.unlink()

        # ---- 1B: hubert features + 32k wavs, then speaker vectors (Pro)
        r.run("GPT_SoVITS/prepare_datasets/2-get-hubert-wav32k.py", {"cnhubert_base_dir": HUBERT, "sv_path": SV},
              lo=5, hi=15, stage="소리 특징 추출", watch=count("4-cnhubert"))
        r.run("GPT_SoVITS/prepare_datasets/2-get-sv.py", {"cnhubert_base_dir": HUBERT, "sv_path": SV},
              lo=15, hi=18, stage="목소리 특징 추출", watch=count("7-sv_cn"))

        # ---- 1C: semantic tokens
        r.run("GPT_SoVITS/prepare_datasets/3-get-semantic.py",
              {"pretrained_s2G": PRE_S2G, "s2config_path": str(s2_base)}, lo=18, hi=22, stage="소리 토큰 만들기")
        part = exp / "6-name2semantic-0.tsv"
        sem = part.read_text(encoding="utf-8").strip("\n").split("\n") if part.exists() else []
        (exp / "6-name2semantic.tsv").write_text("\n".join(["item_name\tsemantic_audio"] + sem) + "\n", encoding="utf-8")
        part.unlink(missing_ok=True)

        prep_done.write_text("ok", encoding="utf-8")

    seen = set()

    def new_files(d, pat):
        out = []
        for p in sorted(d.glob(pat), key=lambda p: p.stat().st_mtime):
            if p.name not in seen:
                seen.add(p.name)
                out.append(p)
        return out

    def checkpoint(name, pct, sovits, gpt):
        path = ck_dir / f"{len(list(ck_dir.glob('*.json'))):02d}.json"
        path.write_text(json.dumps({"sovits": str(sovits), "gpt": str(gpt)}, ensure_ascii=False), encoding="utf-8")
        emit(type="checkpoint", name=name, pct=round(pct), path=str(path))

    # ---- SoVITS (timbre)
    s2 = sovits_config(json.loads(s2_base.read_text(encoding="utf-8")), pl, opts, exp, sov_dir, start_s2g)
    emit(type="info", data={"lr_sovits": s2["train"]["learning_rate"], "lora_rank": s2["train"]["lora_rank"],
                            "text_low_lr_rate": s2["train"]["text_low_lr_rate"]})
    s2_cfg = work / "s2.json"
    s2_cfg.write_text(json.dumps(s2), encoding="utf-8")
    train_log = exp / "train.log"

    s2_epoch = [0]

    def s2_line(line):
        m = re.search(r"Train Epoch: (\d+)", line)
        if m:
            s2_epoch[0] = int(m.group(1))
            return False
        m = re.search(r"INFO:exp:\[([-\d.e, +]+)\]$", line)
        if m:
            try:
                d, g, fm, mel, kl_ssl, kl, step, _lr = [float(x) for x in m.group(1).split(",")]
            except ValueError:
                return False
            emit(type="metric", x=int(step), values={
                "sovits_mel": round(mel, 4), "sovits_gen": round(g + fm + mel + kl_ssl + kl, 4),
                "sovits_disc": round(d, 4)})
        return False

    def s2_progress():
        for p in new_files(sov_dir, "*.pth"):
            m = re.search(r"_e(\d+)_", p.name)
            e = int(m.group(1)) if m else s2_epochs
            name = "최종" if not s1_epochs and e >= s2_epochs else f"음색 {e}/{s2_epochs}회"
            checkpoint(name, 22 + 40 * e / s2_epochs, p,
                       start_s1 if Path(start_s1).is_absolute() else root / start_s1)
        try:
            done = [int(x) for x in re.findall(r"====> Epoch: (\d+)", train_log.read_text(encoding="utf-8", errors="ignore"))]
        except OSError:
            done = []
        return (max(done) if done else 0) / s2_epochs

    s2_done = exp / "s2.done"
    if s2_done.exists():
        print("음색 학습은 이미 끝나 있습니다. 말투 학습부터 이어서 합니다.", flush=True)
    else:
        # GPT-SoVITS picks up from the last save in logs_s2_* by itself when it finds one
        r.run("GPT_SoVITS/s2_train.py", args=("--config", str(s2_cfg)), lo=22, hi=62,
              stage="음색 익히기 (SoVITS)", watch=s2_progress, on_line=s2_line)
    s2_progress()
    sov_final = max(sov_dir.glob("*.pth"), key=lambda p: p.stat().st_mtime, default=None)
    if not sov_final:
        fail("SoVITS 학습 결과 파일이 만들어지지 않았습니다.")
    s2_done.write_text("ok", encoding="utf-8")

    # ---- GPT (speaking style / prosody)
    if not s1_epochs:   # the user chose to keep the base speaking style
        print("말투 학습은 건너뛰고 기본 말투 모델을 그대로 씁니다.", flush=True)
        final_gpt = start_s1 if Path(start_s1).is_absolute() else str(root / start_s1)
        for d in ("3-bert", "4-cnhubert", "5-wav32k", "7-sv_cn", f"logs_s2_{VERSION}", f"logs_s1_{VERSION}"):
            shutil.rmtree(exp / d, ignore_errors=True)
        emit(type="result", data={"sovits": str(sov_final), "gpt": final_gpt})
        emit(type="progress", pct=100, stage="완료")
        return
    s1 = gpt_config(yaml.safe_load((root / "GPT_SoVITS/configs/s1longer-v2.yaml").read_text(encoding="utf-8")),
                    pl, opts, exp, gpt_dir, start_s1)
    emit(type="info", data={"lr_gpt": s1["optimizer"]["lr"]})
    s1_cfg = work / "s1.yaml"
    s1_cfg.write_text(yaml.dump(s1, default_flow_style=False, allow_unicode=True), encoding="utf-8")
    watch = GptWatch(r, s1_epochs)
    s1_line = watch.line

    def s1_progress():
        for p in new_files(gpt_dir, "*.ckpt"):
            m = re.search(r"-e(\d+)\.ckpt$", p.name)
            e = int(m.group(1)) if m else s1_epochs
            name = "최종" if e >= s1_epochs else f"말투 {e}/{s1_epochs}회"
            checkpoint(name, 62 + 37 * e / s1_epochs, sov_final, p)
        return watch.pos / s1_epochs

    r.run("GPT_SoVITS/s1_train.py", args=("--config_file", str(s1_cfg)), lo=62, hi=99,
          stage="말투 익히기 (GPT)", watch=s1_progress, on_line=s1_line)
    s1_progress()
    watch.finish()
    if not list(gpt_dir.glob("*.ckpt")):
        fail("GPT 학습 결과 파일이 만들어지지 않았습니다.")

    # keep the finished weights, drop the bulky intermediate features
    # (the logs_* folders hold multi-GB resume checkpoints; the usable weights are in weights/)
    for d in ("3-bert", "4-cnhubert", "5-wav32k", "7-sv_cn", f"logs_s2_{VERSION}", f"logs_s1_{VERSION}"):
        shutil.rmtree(exp / d, ignore_errors=True)
    emit(type="result", data={"sovits": str(sov_final), "gpt": str(max(gpt_dir.glob('*.ckpt'), key=lambda p: p.stat().st_mtime))})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(*sys.argv[1:4])
