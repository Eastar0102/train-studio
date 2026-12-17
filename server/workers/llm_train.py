"""Worker: teach an LLM the user's way of talking and answering (QLoRA). Runs in the LLM environment.

python -m server.workers.llm_train <model_dir> <train_clips.json>
env LLM_FILES (the base model's folder), LLM_SYSTEM (instruction given before every conversation),
    STUDIO_TRAIN_OPTS {"epochs", "lr", "lora_rank", "max_len", "batch", "saves", "seed"} (missing = automatic)

train_clips.json holds the conversations ({"messages": [...]}): only each one's last answer is learned.
Some are held back as test conversations: their loss shows whether the model learns or only memorizes,
and a few are answered before and after training, so the change can be read and not only measured.

Each saved epoch is a small LoRA adapter (ckpt/epoch-N) plus state.pt, from which a stopped run carries on.
"""
import json
import math
import os
import random
import sys
import time
from pathlib import Path

from server.workers.llm_common import LORA_TARGET, emit, encode, end_text, fail, files, generate, load

N_EXAMPLES = 3


def plan(opts, n, vram_gb, params_b):
    """Settings for this run: what the user set, the rest chosen for the data and the GPU."""
    max_len = int(opts.get("max_len") or (1024 if params_b <= 4.5 or vram_gb >= 16 else 768))
    batch = int(opts.get("batch") or (2 if params_b <= 2 and vram_gb >= 10 else 1))
    epochs = int(opts.get("epochs") or (3 if n >= 300 else 4 if n >= 80 else 6))
    saves = max(1, min(int(opts.get("saves") or epochs), epochs))
    return {"epochs": epochs, "lr": float(opts.get("lr") or 2e-4), "lora_rank": int(opts.get("lora_rank") or 16),
            "max_len": max_len, "batch": batch, "accum": max(1, 8 // batch), "seed": int(opts.get("seed") or 1234),
            "save_at": sorted({max(1, round(epochs * (i + 1) / saves)) for i in range(saves)}),
            "val_n": 0 if n < 20 else min(50, max(4, n // 20))}


def batches(items, size, pad_id):
    import torch
    for i in range(0, len(items), size):
        b = items[i:i + size]
        n = max(len(x[0]) for x in b)
        ids = torch.full((len(b), n), pad_id, dtype=torch.long)
        lab = torch.full((len(b), n), -100, dtype=torch.long)
        att = torch.zeros((len(b), n), dtype=torch.long)
        for j, (x, y) in enumerate(b):
            ids[j, :len(x)], lab[j, :len(y)], att[j, :len(x)] = torch.tensor(x), torch.tensor(y), 1
        yield ids, lab, att


def main(model_dir, data_file):
    import torch
    model_dir = Path(model_dir)
    d = files()
    opts = json.loads(os.environ.get("STUDIO_TRAIN_OPTS") or "{}")
    system = os.environ.get("LLM_SYSTEM") or ""
    data = [x["messages"] for x in json.loads(Path(data_file).read_text(encoding="utf-8"))]
    if not torch.cuda.is_available():
        fail("NVIDIA 그래픽카드를 쓸 수 없어서 학습할 수 없습니다.")
    vram = torch.cuda.get_device_properties(0).total_memory / 1024 ** 3
    cfg = json.loads((d / "config.json").read_text(encoding="utf-8"))
    params_b = sum(f.stat().st_size for f in d.glob("*.safetensors")) / 2 / 1e9   # bf16: 2 bytes a weight
    p = plan(opts, len(data), vram, params_b)
    rng = random.Random(p["seed"])
    torch.manual_seed(p["seed"])

    emit(type="progress", pct=1, stage="준비")
    print(f"기본 모델을 불러오는 중… ({d.name})", flush=True)
    tok, model = load(d, gpu=True)
    end = end_text(tok)

    # the split is kept, so a resumed run tests on the same conversations
    split_file = model_dir / "split.json"
    if split_file.exists():
        val_idx = set(json.loads(split_file.read_text(encoding="utf-8")))
    else:
        val_idx = set(rng.sample(range(len(data)), p["val_n"]))
        split_file.write_text(json.dumps(sorted(val_idx)), encoding="utf-8")
    train, val, skipped = [], [], 0
    for i, msgs in enumerate(data):
        enc = encode(tok, msgs, system, p["max_len"], end)
        if enc is None:
            skipped += 1
            continue
        (val if i in val_idx else train).append(enc)
    if len(train) < 4:
        fail("학습에 쓸 대화가 너무 적습니다. 대화가 너무 길면 빠지니, 데이터를 더 넣거나 ‘한 번에 읽는 길이’를 늘려 주세요.")
    ex_src = [data[i] for i in sorted(val_idx)][:N_EXAMPLES] or data[:N_EXAMPLES]
    examples = [{"q": m[:-1], "want": m[-1]["content"]} for m in ex_src]

    from peft import LoraConfig, PeftModel, get_peft_model
    ck_dir = model_dir / "ckpt"
    ck_dir.mkdir(exist_ok=True)
    state_file = model_dir / "state.pt"
    state = torch.load(state_file, weights_only=True) if state_file.exists() else None
    if state:
        for e, ex in zip(range(len(examples)), state["base_answers"]):
            examples[e]["base"] = ex
    else:
        emit(type="progress", pct=3, stage="학습 전 답변 들어 보기")
        for ex in examples:
            ex["base"] = generate(tok, model, ex["q"], system, max_new=160, temperature=0)[0]

    # recompute activations in the backward pass instead of keeping them. (peft's prepare_model_for_kbit_training
    # is not used: it turns the embeddings to 32 bits, 4GB more for Gemma 3 12B's large vocabulary.)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    if state:
        model = PeftModel.from_pretrained(model, str(ck_dir / f"epoch-{state['epoch']}"), is_trainable=True)
    else:
        model = get_peft_model(model, LoraConfig(r=p["lora_rank"], lora_alpha=p["lora_rank"] * 2, lora_dropout=0.05,
                                                 target_modules=LORA_TARGET, task_type="CAUSAL_LM"))
    model.config.use_cache = False
    params = [x for x in model.parameters() if x.requires_grad]
    for x in params:
        x.data = x.data.float()
    trainable = sum(x.numel() for x in params)
    opt = torch.optim.AdamW(params, lr=p["lr"], weight_decay=0.0)
    steps_per_epoch = math.ceil(len(train) / (p["batch"] * p["accum"]))
    total = steps_per_epoch * p["epochs"]
    warm = max(1, int(total * 0.05))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * 0.5 * (1 + math.cos(math.pi * min(1.0, max(0, s - warm) / max(1, total - warm)))))
    bf16 = torch.cuda.is_bf16_supported()
    dev = next(model.parameters()).device

    def loss_of(ids, lab, att):
        with torch.autocast("cuda", dtype=torch.bfloat16 if bf16 else torch.float16):
            return model(input_ids=ids.to(dev), attention_mask=att.to(dev), labels=lab.to(dev)).loss

    @torch.no_grad()
    def val_loss():
        if not val:
            return None
        model.eval()
        tot = n = 0
        for ids, lab, att in batches(val, p["batch"], tok.pad_token_id):
            tot += float(loss_of(ids, lab, att)) * ids.shape[0]
            n += ids.shape[0]
        model.train()
        return tot / max(1, n)

    history, first, step = [], 1, 0
    if state:
        opt.load_state_dict(state["opt"])
        sched.load_state_dict(state["sched"])
        history, step, first = [list(h) for h in state["history"]], int(state["step"]), state["epoch"] + 1
        for e, v in history:
            if e and (ck_dir / f"epoch-{e}.json").exists():   # not every epoch is saved (중간 결과 수)
                emit(type="checkpoint", name=f"{e}회", pct=round(8 + 89 * e / p["epochs"]), path=str(ck_dir / f"epoch-{e}.json"))
            if v is not None:
                emit(type="metric", x=e * steps_per_epoch, values={"llm_val": round(v, 4)})
        print(f"저장해 둔 {state['epoch']}회까지 이어서 합니다.", flush=True)
    emit(type="info", data={
        "base_model": cfg.get("_name_or_path") or d.name, "epochs": p["epochs"], "batch": p["batch"],
        "grad_accum": p["accum"], "lr": p["lr"], "lora_rank": p["lora_rank"], "max_len": p["max_len"],
        "seed": p["seed"], "clips": len(train), "eval_clips": len(val), "skipped": skipped,
        "trainable_m": round(trainable / 1e6, 1), "precision": "4bit + " + ("bf16" if bf16 else "fp16"),
        "gpu_name": torch.cuda.get_device_name(0), "changed": sorted(k for k in opts if opts[k] not in (None, "")),
    })
    print(f"학습 대화 {len(train)}개, 시험 대화 {len(val)}개, 너무 길어서 뺀 대화 {skipped}개 · "
          f"batch {p['batch']} × {p['accum']}", flush=True)
    if not state:
        v0 = val_loss()
        history.append([0, v0])
        if v0 is not None:
            emit(type="metric", x=0, values={"llm_val": round(v0, 4)})

    model.train()
    t0 = time.time()
    try:
        for epoch in range(first, p["epochs"] + 1):
            order = list(train)
            random.Random(p["seed"] + epoch).shuffle(order)
            opt.zero_grad(set_to_none=True)
            for i, (ids, lab, att) in enumerate(batches(order, p["batch"], tok.pad_token_id)):
                loss = loss_of(ids, lab, att)
                if not torch.isfinite(loss):
                    fail("학습 값이 망가졌습니다(NaN). 고급 설정에서 학습률을 낮춰서 다시 해 주세요.")
                (loss / p["accum"]).backward()
                if (i + 1) % p["accum"] == 0 or (i + 1) * p["batch"] >= len(order):
                    torch.nn.utils.clip_grad_norm_(params, 1.0)
                    opt.step()
                    sched.step()
                    opt.zero_grad(set_to_none=True)
                    step += 1
                    emit(type="metric", x=step, values={"llm_loss": round(float(loss), 4)})
                    done = (epoch - 1) + min(1.0, (i + 1) * p["batch"] / len(order))
                    emit(type="progress", pct=round(8 + 89 * done / p["epochs"], 2),
                         stage=f"말투와 답변 익히기 ({epoch}/{p['epochs']}회)")
                    if step % 20 == 0:
                        print(f"{epoch}회 · {step}/{total} · 오차 {float(loss):.3f} · {(time.time() - t0) / 60:.1f}분", flush=True)
            v = val_loss()
            history.append([epoch, v])
            if v is not None:
                emit(type="metric", x=step, values={"llm_val": round(v, 4)})
                print(f"{epoch}회 끝 · 시험 대화 오차 {v:.3f}", flush=True)
            if epoch in p["save_at"] or epoch == p["epochs"]:
                model.eval()
                answers = [generate(tok, model, ex["q"], system, max_new=160, temperature=0)[0] for ex in examples]
                model.train()
                out = ck_dir / f"epoch-{epoch}"
                model.save_pretrained(str(out))
                (ck_dir / f"epoch-{epoch}.json").write_text(json.dumps(
                    {"adapter": str(out), "val": v, "answers": answers}, ensure_ascii=False), encoding="utf-8")
                torch.save({"epoch": epoch, "step": step, "opt": opt.state_dict(), "sched": sched.state_dict(),
                            "history": history, "base_answers": [ex["base"] for ex in examples]}, state_file)
                emit(type="checkpoint", name=f"{epoch}회", pct=round(8 + 89 * epoch / p["epochs"]),
                     path=str(ck_dir / f"epoch-{epoch}.json"))
    except torch.cuda.OutOfMemoryError:
        fail("그래픽카드 메모리가 부족합니다. 고급 설정에서 ‘한 번에 읽는 길이’를 줄이거나 더 작은 모델을 골라 주세요.")

    saved = [h for h in history if h[0] and (ck_dir / f"epoch-{h[0]}.json").exists()]
    scored = [h for h in saved if h[1] is not None]
    best = min(scored, key=lambda h: h[1])[0] if scored else saved[-1][0]
    after = json.loads((ck_dir / f"epoch-{best}.json").read_text(encoding="utf-8"))["answers"]
    emit(type="result", data={
        "best": f"{best}회", "history": history, "skipped": skipped, "base_val": history[0][1] if history[0][0] == 0 else None,
        "examples": [{"q": ex["q"], "want": ex["want"], "base": ex["base"], "after": a} for ex, a in zip(examples, after)]})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(*sys.argv[1:3])
