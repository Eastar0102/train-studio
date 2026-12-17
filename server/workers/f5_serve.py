"""Worker: keeps F5-TTS loaded and reads sentences in the voice of a reference clip (zero-shot).
Runs in the F5-TTS environment. env F5_FILES: the downloaded folder (model and the vocos vocoder).
Protocol: server/workers/serve_loop.py."""
from server.workers.serve_loop import files, serve

MODEL = "F5TTS_v1_Base/model_1250000.safetensors"
VOCAB = "F5TTS_v1_Base/vocab.txt"


def load():
    import torch
    from f5_tts.api import F5TTS
    d = files("F5_FILES", [MODEL, VOCAB, "vocos/config.yaml", "vocos/pytorch_model.bin"])
    gpu = torch.cuda.is_available()
    tts = F5TTS(model="F5TTS_v1_Base", ckpt_file=str(d / MODEL), vocab_file=str(d / VOCAB),
                vocoder_local_path=str(d / "vocos"), device="cuda" if gpu else "cpu")
    return tts, "GPU" if gpu else "CPU"


def speak(tts, req):
    import soundfile as sf
    if not (req.get("ref_text") or "").strip():   # without it the library would download Whisper to transcribe
        raise RuntimeError("참고 문장의 글자가 없습니다. 데이터 정리에서 문장을 확인해 주세요.")
    wav, sr, _ = tts.infer(ref_file=req["ref"][0], ref_text=req["ref_text"], gen_text=req["text"],
                           speed=float(req.get("speed") or 1.0), show_info=lambda *a: None)
    sf.write(req["out"], wav, sr)
    return {"sec": round(len(wav) / sr, 2)}


if __name__ == "__main__":
    serve(load, speak)
