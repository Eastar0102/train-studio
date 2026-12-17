"""Worker: teach Whisper the user's voice and words (LoRA fine-tuning), then make it usable by faster-whisper.

python -m server.workers.stt_train <model_dir> <train_clips.json>
env STUDIO_TRAIN_OPTS  {"epochs", "batch", "lr", "lora_rank", "seed"} (missing = automatic)
env STUDIO_STT_BASE    Hugging Face id of the base model (openai/whisper-large-v3-turbo)
env STUDIO_LANG        language code (ko, en, ...)

Clips the user checked by hand are the only ones whose text we can trust, so the test sentences
(held out from training, used to measure the error rate before and after) come from those first.

Each epoch saves a small LoRA adapter (ckpt/epoch-N) and the optimizer state (state.pt); a stopped run
carries on from the last saved epoch. At the end the best epoch is merged into the base model and
converted to CTranslate2 (ct2/), the format the studio's own transcription (faster-whisper) reads.
"""
import json
import math
import os
import random
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

MAX_SEC = 29.5        # Whisper hears at most 30 seconds at a time
MAX_TEST = 40


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- pure helpers (tested)
def norm_text(s):
    """What counts when comparing transcripts: letters and digits, no spaces, punctuation or case."""
    s = unicodedata.normalize("NFKC", s or "").lower()
    return "".join(c for c in s if unicodedata.category(c)[0] in "LN")


def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(refs, hyps):
    """Character error rate over a set of sentences (0 = perfect)."""
    errs = total = 0
    for r, h in zip(refs, hyps):
        r, h = norm_text(r), norm_text(h)
        errs += edit_distance(r, h)
        total += len(r)
    return errs / total if total else 0.0


def split(clips, seed=0):
    """Pick the test sentences. Returns (train, test, test_checked).
    Checked clips are trusted: with 6 or more, the test set comes only from them."""
    usable = [c for c in clips if c.get("text", "").strip() and c.get("dur", 0) <= MAX_SEC]
    rng = random.Random(seed)
    checked = [c for c in usable if c.get("checked")]
    if len(checked) >= 6:
        pool, n, ok = checked, min(MAX_TEST, max(3, len(checked) // 4)), True
    else:
        pool, n, ok = usable, min(MAX_TEST, max(3, len(usable) // 10)), False
    if len(usable) < 8:          # too little to hold anything out: test on what we train (said in the report)
        return usable, list(usable), ok
    ids = {c["id"] + c.get("dataset", "") for c in rng.sample(pool, min(n, len(pool)))}
    test = [c for c in usable if c["id"] + c.get("dataset", "") in ids]
    train = [c for c in usable if c["id"] + c.get("dataset", "") not in ids]
    return train, test, ok


def plan(opts, n_clips, vram_gb):
    """Settings for this run: what the user set, the rest chosen for this GPU and data."""
    if "batch" in opts:
        batch = opts["batch"]
    else:
        batch = 8 if (vram_gb or 0) >= 11 else 4 if (vram_gb or 0) >= 7 else 2
    batch = max(1, min(batch, max(1, n_clips)))
    return {
        "epochs": int(opts.get("epochs", 5)),
        "batch": batch,
        "lr": float(opts.get("lr", 1e-4)),
        "lora_rank": int(opts.get("lora_rank", 16)),
        "seed": int(opts.get("seed", 1234)),
    }


# ---------------------------------------------------------------- training
def load_audio(path):
    import librosa
    y, _ = librosa.load(str(path), sr=16000, mono=True)
    return y


def main(model_dir, clips_file):
    # transformers 5 fetches optimized layers ("hub kernels") as code from the internet when a model
    # switches between training and evaluation. Keep everything local: no downloaded code runs here.
    os.environ["USE_HUB_KERNELS"] = "NO"
    os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    import torch
    model_dir = Path(model_dir)
    opts = json.loads(os.environ.get("STUDIO_TRAIN_OPTS") or "{}")
    base_id = os.environ.get("STUDIO_STT_BASE", "openai/whisper-large-v3-turbo")
    lang = os.environ.get("STUDIO_LANG", "ko") or None
    clips = json.loads(Path(clips_file).read_text(encoding="utf-8"))
    cuda = torch.cuda.is_available()
    vram = torch.cuda.get_device_properties(0).total_memory / 1024 ** 3 if cuda else 0
    dev = "cuda" if cuda else "cpu"

    # the split is kept, so a resumed run tests on the same sentences
    split_file = model_dir / "split.json"
    p = plan(opts, len(clips), vram)
    if split_file.exists():
        sp = json.loads(split_file.read_text(encoding="utf-8"))
        key = lambda c: c["id"] + c.get("dataset", "")
        test_keys = set(sp["test"])
        train = [c for c in clips if key(c) not in test_keys and c.get("dur", 0) <= MAX_SEC and c.get("text", "").strip()]
        test = [c for c in clips if key(c) in test_keys]
        test_ok = sp["checked"]
        if sp.get("same"):
            train = list(test)
    else:
        train, test, test_ok = split(clips, p["seed"])
        split_file.write_text(json.dumps({"test": [c["id"] + c.get("dataset", "") for c in test], "checked": test_ok,
                                          "same": train == test}, ensure_ascii=False), encoding="utf-8")
    if not train:
        emit(type="error", message="학습에 쓸 문장이 없습니다. 30초보다 짧고 글자가 있는 문장이 필요합니다.")
        sys.exit(1)
    p["batch"] = min(p["batch"], len(train))
    random.seed(p["seed"])
    torch.manual_seed(p["seed"])

    emit(type="progress", pct=1, stage="기본 모델 준비 (처음에는 1.6GB를 내려받습니다)")
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    from peft import LoraConfig, PeftModel, get_peft_model

    def pretrained(cls, **kw):
        """Use the copy downloaded before without asking the internet; download only the first time."""
        try:
            return cls.from_pretrained(base_id, local_files_only=True, **kw)
        except OSError:
            return cls.from_pretrained(base_id, **kw)

    processor = pretrained(WhisperProcessor)
    amp = torch.bfloat16 if cuda and torch.cuda.is_bf16_supported() else torch.float16
    # the base model only reads (LoRA learns beside it), so it can sit in half precision and use half the memory
    model = pretrained(WhisperForConditionalGeneration, dtype=amp if cuda else torch.float32).to(dev)
    model.config.use_cache = False
    fe, tok = processor.feature_extractor, processor.tokenizer
    tok.set_prefix_tokens(language=lang, task="transcribe")
    start_id = model.config.decoder_start_token_id

    emit(type="progress", pct=4, stage=f"녹음 읽는 중 (문장 {len(train) + len(test)}개)")
    audio = {}
    for c in {c["path"]: c for c in train + test}.values():
        audio[c["path"]] = load_audio(c["path"])

    def features(batch):
        f = fe([audio[c["path"]] for c in batch], sampling_rate=16000, return_tensors="pt")
        return f.input_features.to(dev, dtype=amp if cuda else torch.float32)

    def labels(batch):
        ids = [tok(c["text"]).input_ids[:440] for c in batch]
        ids = [x[1:] if x and x[0] == start_id else x for x in ids]   # the model puts the start token back itself
        n = max(len(x) for x in ids)
        out = torch.full((len(ids), n), -100, dtype=torch.long)
        for i, x in enumerate(ids):
            out[i, :len(x)] = torch.tensor(x)
        return out.to(dev)

    gen_kw = {"language": lang, "task": "transcribe"} if lang else {"task": "transcribe"}

    @torch.no_grad()
    def transcribe_test(m):
        m.eval()
        hyps = []
        for i in range(0, len(test), 8):
            b = test[i:i + 8]
            with torch.autocast(dev, dtype=amp, enabled=cuda):
                out = m.generate(input_features=features(b), max_new_tokens=220, num_beams=1, use_cache=True, **gen_kw)
            hyps += tok.batch_decode(out, skip_special_tokens=True)
        m.train()
        return [h.strip() for h in hyps]

    state_file = model_dir / "state.pt"
    state = torch.load(state_file, weights_only=True) if state_file.exists() else None
    ck_dir = model_dir / "ckpt"
    ck_dir.mkdir(exist_ok=True)

    if state:
        base_cer, base_hyps = state["base_cer"], state["base_hyps"]
        print(f"저장해 둔 {state['epoch']}회까지 이어서 합니다.", flush=True)
    else:
        emit(type="progress", pct=6, stage="학습 전 실력 재기")
        base_hyps = transcribe_test(model)
        base_cer = cer([c["text"] for c in test], base_hyps)
    print(f"학습 전 틀린 글자 비율: {base_cer * 100:.1f}% (문장 {len(test)}개)", flush=True)

    if state:   # carry on with the adapter saved at the last epoch
        model = PeftModel.from_pretrained(model, str(ck_dir / f"epoch-{state['epoch']}"), is_trainable=True)
    else:
        lora = LoraConfig(r=p["lora_rank"], lora_alpha=p["lora_rank"] * 2, lora_dropout=0.05,
                          target_modules=["q_proj", "k_proj", "v_proj", "out_proj", "fc1", "fc2"])
        model = get_peft_model(model, lora)
    # recompute activations in the backward pass instead of keeping them: far less memory, a bit slower
    model.base_model.model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    for x in model.parameters():   # what LoRA learns stays in full precision
        if x.requires_grad:
            x.data = x.data.float()
    params = [x for x in model.parameters() if x.requires_grad]
    trainable = sum(x.numel() for x in params)
    opt = torch.optim.AdamW(params, lr=p["lr"], weight_decay=0.01)
    steps_per_epoch = math.ceil(len(train) / p["batch"])
    total = steps_per_epoch * p["epochs"]
    warm = max(1, int(total * 0.08))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * max(0.05, 1 - max(0, s - warm) / max(1, total - warm)))
    scaler = torch.amp.GradScaler(enabled=cuda and amp == torch.float16)

    history = []   # [[epoch, cer], ...]
    first_epoch, step = 1, 0
    if state:
        opt.load_state_dict(state["opt"])
        sched.load_state_dict(state["sched"])
        history, step, first_epoch = [list(h) for h in state["history"]], int(state["step"]), state["epoch"] + 1
        emit(type="metric", x=0, values={"cer": base_cer})
        for e, c in history:   # show what was already done
            emit(type="checkpoint", name=f"{e}회", pct=round(10 + 85 * e / p["epochs"]),
                 path=str(ck_dir / f"epoch-{e}.json"))
            emit(type="metric", x=e * steps_per_epoch, values={"cer": c})

    emit(type="info", data={
        "base_model": base_id, "lang": lang or "자동", "epochs": p["epochs"], "batch": p["batch"], "lr": p["lr"],
        "lora_rank": p["lora_rank"], "seed": p["seed"], "train_clips": len(train), "test_clips": len(test),
        "test_checked": test_ok, "base_cer": round(base_cer, 4), "trainable_m": round(trainable / 1e6, 1),
        "precision": "bf16" if amp == torch.bfloat16 else "fp16" if cuda else "fp32",
        "gpu_name": torch.cuda.get_device_name(0) if cuda else "CPU", "changed": sorted(opts.keys()),
    })
    if not state:
        emit(type="metric", x=0, values={"cer": base_cer})

    model.train()
    t0 = time.time()
    for epoch in range(first_epoch, p["epochs"] + 1):
        order = list(train)
        random.Random(p["seed"] + epoch).shuffle(order)
        run_loss = None
        for i in range(0, len(order), p["batch"]):
            b = order[i:i + p["batch"]]
            with torch.autocast(dev, dtype=amp, enabled=cuda):
                loss = model(input_features=features(b), labels=labels(b)).loss
            if not torch.isfinite(loss):
                print("이번 묶음은 건너뜁니다 (값이 무한대로 튀었습니다).", flush=True)
                opt.zero_grad(set_to_none=True)
                continue
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(opt)
            scaler.update()
            opt.zero_grad(set_to_none=True)
            sched.step()
            step += 1
            lv = float(loss.detach())
            run_loss = lv if run_loss is None else run_loss * 0.9 + lv * 0.1
            if step % 2 == 0 or step == 1:
                emit(type="metric", x=step, values={"stt_loss": lv})
            done = (epoch - 1) + (i + len(b)) / len(order)
            emit(type="progress", pct=10 + 85 * done / p["epochs"], stage=f"내 말 익히는 중 ({epoch}/{p['epochs']}회)")
        emit(type="progress", pct=10 + 85 * epoch / p["epochs"], stage=f"{epoch}회째 실력 재기")
        hyps = transcribe_test(model)
        c = cer([x["text"] for x in test], hyps)
        history.append([epoch, c])
        emit(type="metric", x=step, values={"cer": c})
        print(f"{epoch}회: 틀린 글자 비율 {c * 100:.1f}% (학습 전 {base_cer * 100:.1f}%) · 오차 {run_loss or 0:.3f} · "
              f"{time.time() - t0:.0f}초", flush=True)
        out = ck_dir / f"epoch-{epoch}"
        model.save_pretrained(str(out))
        (ck_dir / f"epoch-{epoch}.json").write_text(json.dumps({
            "adapter": str(out / "adapter_model.safetensors"), "cer": c,
            "examples": [[t["text"], bh, h] for t, bh, h in list(zip(test, base_hyps, hyps))[:8]],
        }, ensure_ascii=False), encoding="utf-8")
        torch.save({"epoch": epoch, "step": step, "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "history": history, "base_cer": base_cer, "base_hyps": base_hyps}, state_file)
        emit(type="checkpoint", name=f"{epoch}회", pct=round(10 + 85 * epoch / p["epochs"]),
             path=str(ck_dir / f"epoch-{epoch}.json"))

    # ---- the best epoch becomes the model the studio uses
    best_epoch, best_cer = min(history, key=lambda h: (round(h[1], 4), -h[0]))
    emit(type="progress", pct=96, stage=f"{best_epoch}회 결과를 받아쓰기용으로 바꾸는 중")
    del opt, sched, params
    model = model.cpu()
    del model
    if cuda:
        torch.cuda.empty_cache()
    base = pretrained(WhisperForConditionalGeneration, dtype=torch.float32)
    merged = PeftModel.from_pretrained(base, str(ck_dir / f"epoch-{best_epoch}")).merge_and_unload()
    merged.config.use_cache = True
    tmp = model_dir / "merged.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    merged.to(torch.float16).save_pretrained(str(tmp))
    processor.save_pretrained(str(tmp))
    del merged, base
    ct2 = model_dir / "ct2"
    shutil.rmtree(ct2, ignore_errors=True)
    from ctranslate2.converters import TransformersConverter
    copy = [f for f in ("tokenizer.json", "preprocessor_config.json") if (tmp / f).exists()]
    TransformersConverter(str(tmp), copy_files=copy).convert(str(ct2), quantization="float16")
    # faster-whisper reads the audio settings (128 mel bands for large-v3) from this file;
    # newer transformers save them inside processor_config.json instead, so write it ourselves
    (ct2 / "preprocessor_config.json").write_text(fe.to_json_string(), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    ex = json.loads((ck_dir / f"epoch-{best_epoch}.json").read_text(encoding="utf-8"))["examples"]
    emit(type="result", data={"best": f"{best_epoch}회", "base_cer": base_cer, "cer": best_cer,
                              "history": history, "examples": ex, "ct2": str(ct2), "test_checked": test_ok})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
