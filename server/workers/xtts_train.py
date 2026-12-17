"""Worker: fine-tune XTTS v2 on the user's clips. Runs in the XTTS environment (see envs.py).

python -m server.workers.xtts_train <model_dir> <train_clips.json>
env XTTS_FILES (official files), STUDIO_LANG, STUDIO_TRAIN_OPTS

Like the official recipe, only the GPT part (which turns text into sound tokens, and carries the
speaker's way of talking) is trained; the decoder that makes the waveform stays as it is. The loop is
our own rather than coqui's Trainer, so progress, curves and checkpoints come out the way the studio
reads them, and a checkpoint holds only the GPT weights (safetensors, half precision, ~0.8GB) instead
of the whole model with its optimizer.

Resuming: checkpoints in <model_dir>/ckpt are reported again and training carries on after the last
one, from its weights (with a fresh optimizer).
"""
import json
import math
import os
import random
import re
import sys
import time
from pathlib import Path

from server.workers.xtts_common import LANGS, MAX_WAV_SEC, emit, fail, files, gpt_state, put_gpt, safe_loading


def plan(opts, n_clips, vram_gb):
    """Settings for this run: what the user set, the rest chosen for the data and the GPU."""
    batch = opts.get("batch") or (4 if vram_gb >= 20 else 2 if vram_gb >= 10 else 1)
    epochs = int(opts.get("epochs") or 6)
    saves = max(1, min(int(opts.get("saves") or 3), epochs))
    keep = sorted({max(1, round(epochs * (i + 1) / saves)) for i in range(saves)})
    return {"epochs": epochs, "batch": int(batch), "accum": max(1, 4 // int(batch)),
            "lr": float(opts.get("lr") or 5e-6), "seed": int(opts.get("seed") or 1234), "save_at": keep,
            "eval_n": 0 if n_clips < 12 else min(20, max(2, n_clips // 10))}


def ck_epoch(p):
    m = re.match(r"epoch-(\d+)\.safetensors$", p.name)
    return int(m.group(1)) if m else None


def main(model_dir, manifest):
    import torch
    from safetensors.torch import save_file
    from TTS.config.shared_configs import BaseDatasetConfig
    from TTS.tts.configs.xtts_config import XttsAudioConfig
    from TTS.tts.layers.xtts.trainer.gpt_trainer import GPTArgs, GPTTrainer, GPTTrainerConfig

    model_dir = Path(model_dir)
    clips = json.loads(Path(manifest).read_text(encoding="utf-8"))
    opts = json.loads(os.environ.get("STUDIO_TRAIN_OPTS") or "{}")
    lang = LANGS.get((os.environ.get("STUDIO_LANG") or "ko").split("-")[0], "ko")
    d = files()
    safe_loading()
    if not torch.cuda.is_available():
        fail("NVIDIA 그래픽카드를 쓸 수 없어서 학습할 수 없습니다. 빠른 복제는 그래픽카드 없이도 됩니다.")
    dev = torch.device("cuda")
    vram = torch.cuda.get_device_properties(0).total_memory / 1024 ** 3
    emit(type="progress", pct=1, stage="준비")

    usable = [c for c in clips if 1.0 <= c["dur"] <= MAX_WAV_SEC and c["text"].strip()]
    p = plan(opts, len(usable), vram)
    random.Random(p["seed"]).shuffle(usable)
    torch.manual_seed(p["seed"])

    args = GPTArgs(max_conditioning_length=132300, min_conditioning_length=66150, debug_loading_failures=False,
                   max_wav_length=int(MAX_WAV_SEC * 22050), max_text_length=200,
                   mel_norm_file=str(d / "mel_stats.pth"), dvae_checkpoint=str(d / "dvae.pth"),
                   xtts_checkpoint=str(d / "model.pth"), tokenizer_file=str(d / "vocab.json"),
                   gpt_num_audio_tokens=1026, gpt_start_audio_token=1024, gpt_stop_audio_token=1025,
                   gpt_use_masking_gt_prompt_approach=True, gpt_use_perceiver_resampler=True)
    run = model_dir / "xtts_run"
    run.mkdir(parents=True, exist_ok=True)
    config = GPTTrainerConfig(
        epochs=p["epochs"], output_path=str(run), model_args=args, run_name="studio", project_name="studio",
        dashboard_logger="tensorboard", audio=XttsAudioConfig(sample_rate=22050, dvae_sample_rate=22050, output_sample_rate=24000),
        datasets=[BaseDatasetConfig(formatter="coqui", dataset_name="studio", path=str(model_dir), language=lang)],
        batch_size=p["batch"], eval_batch_size=p["batch"], num_loader_workers=0, num_eval_loader_workers=0,
        optimizer="AdamW", optimizer_wd_only_on_weights=True,
        optimizer_params={"betas": [0.9, 0.96], "eps": 1e-8, "weight_decay": 1e-2}, lr=p["lr"],
        test_sentences=[], training_seed=p["seed"])
    emit(type="progress", pct=3, stage="준비")
    print("XTTS v2 기본 모델을 불러오는 중…", flush=True)
    model = GPTTrainer(config)

    # sentences the tokenizer cannot take (too long, unknown characters) are left out here,
    # not skipped silently inside the data loader
    samples, skipped = [], 0
    for c in usable:
        try:
            ids = model.xtts.tokenizer.encode(c["text"], lang)
        except Exception:
            ids = None
        if not ids or len(ids) > 200 or 1 in ids:
            skipped += 1
            continue
        samples.append({"text": c["text"], "audio_file": c["path"], "speaker_name": "me", "language": lang,
                        "root_path": "", "audio_unique_name": c["id"]})
    skipped += len(clips) - len(usable)
    if len(samples) < 2:
        fail("학습에 쓸 수 있는 문장이 너무 적습니다. 1~11초 길이의 문장이 더 필요합니다.")
    eval_s, train_s = samples[:p["eval_n"]], samples[p["eval_n"]:]

    ck_dir = model_dir / "ckpt"
    ck_dir.mkdir(exist_ok=True)
    done = sorted((e, f) for f in ck_dir.glob("epoch-*.safetensors") if (e := ck_epoch(f)) is not None)
    start, history = 1, []
    hist_file = ck_dir / "history.json"
    if done:
        history = json.loads(hist_file.read_text(encoding="utf-8")) if hist_file.exists() else []
        put_gpt(model.xtts.gpt, {k: v.float() for k, v in gpt_state(done[-1][1]).items()})
        start = done[-1][0] + 1
        for e, f in done:
            emit(type="checkpoint", name=f"{e}회", pct=round(8 + 90 * e / p["epochs"]), path=str(f))
        print(f"저장해 둔 {done[-1][0]}회차부터 이어서 합니다.", flush=True)
    elif os.environ.get("XTTS_START"):   # continuing from another trained XTTS model
        put_gpt(model.xtts.gpt, {k: v.float() for k, v in gpt_state(os.environ["XTTS_START"]).items()})
        print(f"다른 모델의 학습 결과에서 시작합니다: {os.environ['XTTS_START']}", flush=True)

    model.to(dev)
    loader = model.get_data_loader(config, is_eval=False, samples=train_s, verbose=False)
    eval_loader = model.get_data_loader(config, is_eval=True, samples=eval_s, verbose=False) if eval_s else None
    opt = model.get_optimizer()
    gpt_params = [q for q in model.xtts.gpt.parameters() if q.requires_grad]
    use_bf16 = torch.cuda.is_bf16_supported()
    steps_per_epoch = max(1, len(loader))
    total = steps_per_epoch * p["epochs"]
    changed = sorted(k for k in opts if opts[k] not in (None, ""))
    emit(type="info", data={"version": "XTTS v2 (GPT 부분 학습)", "lang": lang, "epochs": p["epochs"], "batch": p["batch"],
                            "grad_accum": p["accum"], "lr": p["lr"], "clips": len(train_s), "eval_clips": len(eval_s),
                            "skipped": skipped, "changed": changed, "precision": "bf16" if use_bf16 else "fp32",
                            "gpu_name": torch.cuda.get_device_name(0)})
    print(f"학습 문장 {len(train_s)}개, 시험 문장 {len(eval_s)}개, 뺀 문장 {skipped}개 · batch {p['batch']} × {p['accum']}",
          flush=True)

    def on_device(batch):
        batch = model.format_batch(batch)
        batch = {k: (v.to(dev) if torch.is_tensor(v) else v) for k, v in batch.items()}
        return model.format_batch_on_device(batch)

    def losses(batch, train):
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=use_bf16):
            _, ld = (model.train_step if train else model.eval_step)(batch, None)
        return ld

    def evaluate():
        if not eval_loader:
            return None
        model.eval()
        vals = []
        with torch.no_grad():
            for batch in eval_loader:
                vals.append(float(losses(on_device(batch), False)["loss_mel_ce"]))
        return sum(vals) / max(1, len(vals))

    step = (start - 1) * steps_per_epoch
    t0 = time.time()
    try:
        if start == 1 and eval_loader:
            v = evaluate()
            history.append({"epoch": 0, "val": v})
            emit(type="metric", x=0, values={"xtts_val": round(v, 4)})
        for epoch in range(start, p["epochs"] + 1):
            model.eval()                 # like the recipe: only the GPT learns, the rest stays fixed
            model.xtts.gpt.train()
            opt.zero_grad(set_to_none=True)
            for i, batch in enumerate(loader):
                ld = losses(on_device(batch), True)
                (ld["loss"] / p["accum"]).backward()
                if (i + 1) % p["accum"] == 0 or i + 1 == steps_per_epoch:
                    torch.nn.utils.clip_grad_norm_(gpt_params, 1.0)
                    opt.step()
                    opt.zero_grad(set_to_none=True)
                step += 1
                if not math.isfinite(float(ld["loss"])):
                    fail("학습 값이 망가졌습니다(NaN). 학습률을 낮춰서 다시 해 주세요.")
                if step % 5 == 0 or i + 1 == steps_per_epoch:
                    emit(type="metric", x=step, values={"xtts_mel": round(float(ld["loss_mel_ce"]), 4),
                                                        "xtts_text": round(float(ld["loss_text_ce"]), 4)})
                el = time.time() - t0
                emit(type="progress", pct=round(8 + 90 * step / total, 2), stage="말투와 음색 익히기")
                if step % 20 == 0:
                    print(f"{epoch}회차 {i + 1}/{steps_per_epoch} · loss {float(ld['loss']):.3f} · {el / 60:.1f}분", flush=True)
            v = evaluate()
            history.append({"epoch": epoch, "val": v})
            if v is not None:
                emit(type="metric", x=step, values={"xtts_val": round(v, 4)})
                print(f"{epoch}회차 끝 · 시험 문장 오차 {v:.3f}", flush=True)
            if epoch in p["save_at"] or epoch == p["epochs"]:
                f = ck_dir / f"epoch-{epoch}.safetensors"
                state = {k: t.detach().to("cpu", torch.float16).clone().contiguous()
                         for k, t in model.xtts.gpt.state_dict().items() if not k.startswith("gpt_inference.")}
                tmp = f.with_suffix(".part")
                save_file(state, str(tmp))
                tmp.replace(f)
                hist_file.write_text(json.dumps(history), encoding="utf-8")
                emit(type="checkpoint", name=f"{epoch}회", pct=round(8 + 90 * epoch / p["epochs"]), path=str(f))
    except torch.cuda.OutOfMemoryError:
        fail("그래픽카드 메모리가 부족합니다. 고급 설정에서 ‘한 번에 보는 문장 수’를 1로 줄여 보세요.")

    saved = [h for h in history if h["epoch"] in p["save_at"] or h["epoch"] == p["epochs"]]
    scored = [h for h in saved if h["val"] is not None]
    best = min(scored, key=lambda h: h["val"])["epoch"] if scored else p["epochs"]
    emit(type="result", data={"best": f"{best}회", "history": history, "skipped": skipped,
                              "base_val": history[0]["val"] if history and history[0]["epoch"] == 0 else None})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(*sys.argv[1:3])
