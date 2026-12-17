"""Worker: keeps CosyVoice 2 loaded and reads sentences in the voice of a reference clip (zero-shot).
Runs in the CosyVoice environment, whose import path holds the official code (envs.py "sources").
env COSY_FILES: the downloaded model folder. Protocol: server/workers/serve_loop.py."""
from server.workers.serve_loop import files, serve


def load():
    import torch
    from cosyvoice.cli.cosyvoice import CosyVoice2
    d = files("COSY_FILES", ["cosyvoice2.yaml", "llm.pt", "flow.pt", "hift.pt", "campplus.onnx",
                             "speech_tokenizer_v2.onnx", "CosyVoice-BlankEN"])
    gpu = torch.cuda.is_available()
    return CosyVoice2(str(d), load_jit=False, load_trt=False, fp16=gpu), "GPU" if gpu else "CPU"


def speak(m, req):
    import soundfile as sf
    import torch
    if not (req.get("ref_text") or "").strip():
        raise RuntimeError("참고 문장의 글자가 없습니다. 데이터 정리에서 문장을 확인해 주세요.")
    parts = [o["tts_speech"] for o in m.inference_zero_shot(req["text"], req["ref_text"], req["ref"][0], stream=False,
                                                              speed=float(req.get("speed") or 1.0))]
    wav = torch.cat(parts, dim=1).squeeze(0).cpu().numpy()
    sf.write(req["out"], wav, m.sample_rate)
    return {"sec": round(len(wav) / m.sample_rate, 2)}


if __name__ == "__main__":
    serve(load, speak)
