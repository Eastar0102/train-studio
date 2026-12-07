"""Audio helpers: probe length, convert to a clean mono wav, judge clip quality."""
import json
import shutil
import subprocess

import numpy as np
import soundfile as sf

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
NOWIN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def duration(path):
    try:
        return float(sf.info(str(path)).duration)
    except Exception:
        pass
    if FFPROBE:
        out = subprocess.run(
            [FFPROBE, "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
            capture_output=True, text=True, **NOWIN,
        ).stdout
        try:
            return float(json.loads(out)["format"]["duration"])
        except (ValueError, KeyError):
            pass
    import librosa
    return float(librosa.get_duration(path=str(path)))


def to_wav(src, dst, sr=44100):
    """Any audio file -> mono 16-bit wav at sr."""
    if FFMPEG:
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", str(dst)],
            check=True, **NOWIN,
        )
        return
    import librosa
    y, _ = librosa.load(str(src), sr=sr, mono=True)
    sf.write(str(dst), y, sr, subtype="PCM_16")


def quality_flags(y, sr):
    """Cheap checks a beginner would want flagged. Returns (flags, snr_db)."""
    flags = []
    dur = len(y) / sr
    if dur < 1.0:
        flags.append("short")
    if dur > 15.0:
        flags.append("long")
    if len(y) == 0:
        return flags + ["empty"], 0.0
    peak_frac = float(np.mean(np.abs(y) >= 0.999))
    if peak_frac > 0.001:
        flags.append("clip")
    frame = max(1, int(sr * 0.03))
    n = len(y) // frame
    snr = 99.0
    if n >= 8:
        rms = np.sqrt(np.mean(y[: n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12)
        db = 20 * np.log10(rms)
        snr = float(np.percentile(db, 90) - np.percentile(db, 10))
        if snr < 18:
            flags.append("noise")
    return flags, snr
