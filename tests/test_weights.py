import os
import pickle

import numpy as np
import pytest
from safetensors.numpy import save_file

from server import weights


def test_safetensors_detected_by_header(tmp_path):
    p = tmp_path / "voice.safetensors"
    save_file({"enc_p.proj.weight": np.zeros((4, 4), np.float32), "dec.ups.0.weight": np.zeros((2, 2), np.float32),
               "ssl_proj.weight": np.zeros(3, np.float32)}, str(p))
    r = weights.inspect(p)
    assert r["ok"] and r["detected"] == "gpt_sovits" and r["tensors"] == 3


class Evil:
    def __init__(self, marker):
        self.marker = marker

    def __reduce__(self):
        return (open, (self.marker, "w"))   # creating the file would prove code ran


def test_malicious_pickle_is_refused_without_running(tmp_path):
    pytest.importorskip("torch")
    marker = tmp_path / "pwned.txt"
    p = tmp_path / "evil.pth"
    p.write_bytes(pickle.dumps({"weight": Evil(str(marker))}))
    r = weights.inspect(p)
    assert r["ok"] is False
    assert not marker.exists()


def test_start_weights_loader_refuses_code(tmp_path):
    torch = pytest.importorskip("torch")
    from server.workers import gsv_start_weights as gsw
    marker = tmp_path / "pwned2.txt"
    p = tmp_path / "evil_zip.pth"
    torch.save({"weight": {"a": Evil(str(marker))}}, str(p))
    with pytest.raises(pickle.UnpicklingError):
        gsw.load(str(p))
    assert not marker.exists()


def test_start_weights_merge_fills_missing_keys(tmp_path):
    torch = pytest.importorskip("torch")
    from server.workers import gsv_start_weights as gsw
    base, trained, out = tmp_path / "base.pth", tmp_path / "trained.pth", tmp_path / "out.pth"
    torch.save({"weight": {"enc_q.w": torch.ones(2), "dec.w": torch.zeros(2)}}, str(base))
    torch.save({"weight": {"dec.w": torch.full((2,), 7.0, dtype=torch.float16)}}, str(trained))
    raw = trained.read_bytes()
    trained.write_bytes(b"05" + raw[2:])   # GPT-SoVITS's version tag in place of "PK"
    gsw.main(str(base), str(trained), str(out))
    merged = torch.load(str(out), weights_only=True)["weight"]
    assert merged["enc_q.w"].tolist() == [1.0, 1.0]          # from the base model
    assert merged["dec.w"].tolist() == [7.0, 7.0]            # from the trained weights, base dtype
    assert merged["dec.w"].dtype == torch.float32
