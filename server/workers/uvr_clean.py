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


PIECE, OVERLAP = 300, 2   # seconds: long recordings go through in pieces, joined with a short crossfade


def separate(step, m, cur, work):
    """One step on one piece (a 44.1 kHz stereo wav) -> the cleaned wav."""
    voice_dir, rest_dir = work / "voice", work / "rest"
    if step == "vocals":
        m.run_folder(str(cur), str(voice_dir), str(rest_dir), "wav")
        found = list(voice_dir.glob("*.wav"))
    else:
        # this class names its arguments the other way round: the dry voice is written as vocal_*
        m._path_audio_(str(cur), str(rest_dir), str(voice_dir), "wav", False)
        found = list(voice_dir.glob("vocal_*.wav")) + list(rest_dir.glob("vocal_*.wav"))
    if not found:
        print(f"@@FAILED {step}", flush=True)
        sys.exit(4)
    return found[0]


def main(root, src, out, steps):
    """src: a mono wav at 44.1 kHz (prep.py converts to it). out: a mono wav, written piece by piece.
    The separation models keep a whole input several times over in memory, so an hour-long recording
    in one go needs over 10GB and shows no progress: five minutes at a time needs well under 1GB."""
    root = Path(root).resolve()
    os.chdir(root)
    sys.path[:0] = [str(root / "tools" / "uvr5"), str(root)]
    import torch
    torch.load = functools.partial(torch.load, weights_only=True)   # never run code from a weights file
    import librosa
    import numpy as np
    import soundfile as sf
    device = "cuda" if torch.cuda.is_available() else "cpu"
    half = device == "cuda"
    weights = root / "tools" / "uvr5" / "uvr5_weights"
    steps = [x for x in steps.split(",") if x]
    models = {}
    for step in steps:
        model = weights / MODELS[step]
        if not model.exists():
            print(f"@@MISSING {model.name}", flush=True)
            sys.exit(3)
        if step == "vocals":
            from bsroformer import Roformer_Loader
            models[step] = Roformer_Loader(model_path=str(model), config_path=str(model.with_suffix(".yaml")),
                                           device=device, is_half=half)
        else:
            from vr import AudioPreDeEcho
            models[step] = AudioPreDeEcho(agg=10, model_path=str(model), device=device, is_half=half)

    info = sf.info(str(src))
    sr, n = info.samplerate, info.frames
    P, O = PIECE * sr, OVERLAP * sr
    starts = list(range(0, n, P)) or [0]
    tmp = Path(tempfile.mkdtemp(prefix="uvr-", dir=Path(out).parent))
    try:
        with sf.SoundFile(str(out), "w", sr, 1, "PCM_16") as w:
            tail = None
            for k, s in enumerate(starts):
                y, _ = sf.read(str(src), start=s, stop=min(n, s + P + O), dtype="float32", always_2d=True)
                y = y.mean(axis=1)
                work = tmp / str(k)
                work.mkdir()
                cur = work / "input.wav"
                sf.write(str(cur), np.stack([y, y]).T, sr)          # both models expect stereo
                for i, step in enumerate(steps):
                    sub = work / str(i)
                    cur = separate(step, models[step], cur, sub)
                z, zr = sf.read(str(cur), dtype="float32", always_2d=True)
                z = z.mean(axis=1)
                if zr != sr:
                    z = librosa.resample(z, orig_sr=zr, target_sr=sr)
                z = np.pad(z[:len(y)], (0, max(0, len(y) - len(z))))
                if tail is not None:                                  # crossfade over the overlap
                    m = min(len(tail), len(z))
                    f = np.linspace(0, 1, m, dtype=np.float32)
                    z[:m] = tail[:m] * (1 - f) + z[:m] * f
                if s + P >= n:
                    w.write(np.clip(z, -1, 1))
                else:
                    w.write(np.clip(z[:P], -1, 1))
                    tail = z[P:]
                shutil.rmtree(work, ignore_errors=True)
                if device == "cuda":
                    torch.cuda.empty_cache()
                print(f"@@PART {k + 1} {len(starts)}", flush=True)
        print(f"{', '.join(steps)} 완료", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
