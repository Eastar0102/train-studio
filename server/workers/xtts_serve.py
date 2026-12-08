"""Worker: keeps XTTS v2 loaded and reads sentences on request. Runs in the XTTS environment.

python -m server.workers.xtts_serve
env XTTS_FILES

One request per line on stdin, one answer per line on stdout (other lines are the library's log):
  {"id": 1, "text": "...", "lang": "ko", "ref": ["a.wav", ...], "ckpt": null | "epoch-3.safetensors", "out": "x.wav", "speed": 1.0}
  @@{"id": 1, "ok": true, "sec": 2.4, "device": "GPU"}   or   @@{"id": 1, "ok": false, "error": "..."}
"""
import json
import sys
import time
import traceback

from server.workers.xtts_common import LANGS, files, gpt_state, load_config, put_gpt, safe_loading


def reply(**r):
    print("@@" + json.dumps(r, ensure_ascii=False), flush=True)


def main():
    import torch
    import soundfile as sf
    from TTS.tts.models.xtts import Xtts

    d = files()
    safe_loading()
    gpu = torch.cuda.is_available()
    dev = "cuda" if gpu else "cpu"
    model = Xtts.init_from_config(load_config(d))
    model.load_checkpoint(model.config, checkpoint_dir=str(d), eval=True)   # reads model.pth without changing it
    model.to(dev)
    base = {k: v.detach().clone().cpu() for k, v in model.gpt.state_dict().items() if not k.startswith("gpt_inference.")}
    cur, latents = None, {}
    reply(id=0, ok=True, ready=True, device="GPU" if gpu else "CPU")

    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
            ck = req.get("ckpt") or None
            if ck != cur:
                put_gpt(model.gpt, {k: v.float() for k, v in (gpt_state(ck) if ck else base).items()})
                model.gpt.init_gpt_for_inference(kv_cache=model.args.kv_cache)
                model.gpt.eval()
                cur, latents = ck, {}   # conditioning comes from the GPT too
            refs = tuple(req["ref"])
            if refs not in latents:
                latents[refs] = model.get_conditioning_latents(audio_path=list(refs), gpt_cond_len=30, max_ref_length=60)
            cond, spk = latents[refs]
            t0 = time.time()
            with torch.inference_mode():
                out = model.inference(req["text"], LANGS.get(req.get("lang") or "ko", "ko"), cond, spk,
                                      speed=float(req.get("speed") or 1.0), enable_text_splitting=True)
            wav = out["wav"]
            wav = wav.cpu().numpy() if torch.is_tensor(wav) else wav
            sf.write(req["out"], wav, 24000)
            reply(id=req.get("id"), ok=True, sec=round(len(wav) / 24000, 2), took=round(time.time() - t0, 1),
                  device="GPU" if gpu else "CPU")
        except Exception as e:
            traceback.print_exc()
            reply(id=(req.get("id") if isinstance(locals().get("req"), dict) else None), ok=False, error=str(e)[:300])


if __name__ == "__main__":
    main()
