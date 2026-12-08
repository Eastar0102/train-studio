"""Recording cleanup goes through long recordings five minutes at a time: progress is reported per piece and
the pieces join back into one file of the same length with no seam. A stand-in plays the separation model."""
import json
import os
import sys

import numpy as np
import soundfile as sf

from server.workers import prep

FAKE = '''
import soundfile as sf
from pathlib import Path
class Roformer_Loader:
    def __init__(self, **kw): pass
    def run_folder(self, src, voice, rest, fmt):
        y, sr = sf.read(src)
        Path(voice).mkdir(parents=True, exist_ok=True)
        sf.write(str(Path(voice) / "x_vocals.wav"), y * 0.5, sr)
'''


def test_long_recording_is_cleaned_in_pieces(tmp_path, monkeypatch, capsys):
    root = tmp_path / "gsv"
    (root / "tools" / "uvr5" / "uvr5_weights").mkdir(parents=True)
    (root / "tools" / "uvr5" / "bsroformer.py").write_text(FAKE)
    (root / "tools" / "uvr5" / "uvr5_weights" / "model_bs_roformer_ep_317_sdr_12.9755.ckpt").write_bytes(b"")
    ds = tmp_path / "ds"
    (ds / "raw").mkdir(parents=True)
    sr = 44100
    t = np.arange(int(sr * 60 * 12.3)) / sr                   # 12.3 minutes: three pieces
    y = (0.4 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    sf.write(str(ds / "raw" / "long.wav"), y, sr)
    monkeypatch.setenv("GSV_ROOT", str(root))
    monkeypatch.setenv("GSV_PYTHON", sys.executable)
    monkeypatch.setattr(prep, "to_wav", lambda src, dst, sr=44100: sf.write(str(dst), sf.read(str(src))[0], sr, subtype="PCM_16"))

    out = prep.clean_all(ds, [{"name": "long.wav", "dur": len(y) / sr}], ["vocals"], len(y) / sr)
    z, zr = sf.read(str(out["long.wav"]), dtype="float32")
    assert zr == sr and len(z) == len(y)
    assert np.abs(z - y * 0.5).max() < 2e-4                  # the seams are invisible
    events = [json.loads(l[2:]) for l in capsys.readouterr().out.splitlines() if l.startswith("@@{")]
    stages = [e["stage"] for e in events if e["type"] == "progress"]
    assert [s[-3:] for s in stages[1:]] == ["1/3", "2/3", "3/3"]
    assert [round(e["pct"]) for e in events][-1] == 39
    assert sorted(p.name for p in (ds / "clean").iterdir()) == ["long.wav.vocals.wav"]   # no leftovers
