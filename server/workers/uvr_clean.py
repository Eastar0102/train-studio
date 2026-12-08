"""Clean one recording with the separation models that ship with GPT-SoVITS (tools/uvr5).

<gsv python> -s uvr_clean.py <gsv_root> <input> <output.wav> <steps>
steps: comma-separated, applied in order
  vocals    keep the voice, drop music and background noise (BS-RoFormer)
  dereverb  take out room echo and reverb (VR DeEcho-DeReverb)

Runs inside GPT-SoVITS's own Python (it has the model code and its dependencies), started by
workers/prep.py. Weights are loaded with weights_only=True, like everywhere else in the studio.
"""
import functools
import os
import shutil
import sys
import tempfile
from pathlib import Path

MODELS = {
    "vocals": "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
    "dereverb": "VR-DeEchoDeReverb.pth",
}


def main(root, src, out, steps):
    root = Path(root).resolve()
    os.chdir(root)
    sys.path[:0] = [str(root / "tools" / "uvr5"), str(root)]
    import torch
    torch.load = functools.partial(torch.load, weights_only=True)   # never run code from a weights file
    device = "cuda" if torch.cuda.is_available() else "cpu"
    half = device == "cuda"
    weights = root / "tools" / "uvr5" / "uvr5_weights"
    tmp = Path(tempfile.mkdtemp(prefix="uvr-", dir=Path(out).parent))
    try:
        # both models expect 44.1 kHz stereo (GPT-SoVITS's own UI converts the same way)
        import librosa
        import numpy as np
        import soundfile as sf
        y, _ = librosa.load(str(src), sr=44100, mono=False)
        if y.ndim == 1:
            y = np.stack([y, y])
        cur = tmp / "input.wav"
        sf.write(str(cur), y[:2].T, 44100)
        for i, step in enumerate(s for s in steps.split(",") if s):
            model = weights / MODELS[step]
            if not model.exists():
                print(f"@@MISSING {model.name}", flush=True)
                sys.exit(3)
            voice_dir, rest_dir = tmp / f"{i}-voice", tmp / f"{i}-rest"
            if step == "vocals":
                from bsroformer import Roformer_Loader
                m = Roformer_Loader(model_path=str(model), config_path=str(model.with_suffix(".yaml")),
                                    device=device, is_half=half)
                m.run_folder(str(cur), str(voice_dir), str(rest_dir), "wav")
                found = list(voice_dir.glob("*.wav"))
            else:
                from vr import AudioPreDeEcho
                m = AudioPreDeEcho(agg=10, model_path=str(model), device=device, is_half=half)
                # this class names its arguments the other way round: the dry voice is written as vocal_*
                m._path_audio_(str(cur), str(rest_dir), str(voice_dir), "wav", False)
                found = list(voice_dir.glob("vocal_*.wav")) + list(rest_dir.glob("vocal_*.wav"))
            if not found:
                print(f"@@FAILED {step}", flush=True)
                sys.exit(4)
            cur = found[0]
            del m
            if device == "cuda":
                torch.cuda.empty_cache()
            print(f"{step} 완료", flush=True)
        shutil.copyfile(cur, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
