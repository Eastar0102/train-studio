"""GPT-SoVITS training settings, checked without a GPU: the plan, and the configs handed to its trainers."""
import json
import os
from pathlib import Path

import pytest
import yaml

from server.workers.gsv_train import gpt_config, plan, sovits_config

GSV = Path(os.environ.get("GSV_ROOT", r"C:\Projects\GPT-SoVITS-v2pro-20250604"))
S2 = {"train": {"learning_rate": 0.0001, "text_low_lr_rate": 0.4, "seed": 1234, "fp16_run": True},
      "model": {}, "data": {}}
S1 = {"train": {"seed": 1234, "precision": "16-mixed"}, "optimizer": {"lr": 0.01}}


def test_automatic_plan():
    p = plan({}, 8, 100, vram_gb=10)
    assert (p["s2_epochs"], p["s2_every"]) == (8, 4)        # two saves
    assert (p["s1_epochs"], p["s1_every"]) == (15, 5)       # ~15/8 of SoVITS, three saves
    assert p["batch"] == 5 and p["fp16"] is True and p["seed"] is None


def test_last_epoch_is_always_saved():
    for e in range(1, 30):
        for saves in range(1, 6):
            p = plan({"epochs": e, "saves_sovits": saves, "saves_gpt": saves}, 8, 50, 8)
            assert p["s2_epochs"] % p["s2_every"] == 0 and p["s2_epochs"] >= 1
            assert p["s1_epochs"] % p["s1_every"] == 0


def test_gpt_can_be_skipped():
    p = plan({"epochs_gpt": 0}, 8, 50, 8)
    assert p["s1_epochs"] == 0 and p["s1_every"] == 0


def test_user_settings_land_in_both_configs(tmp_path):
    opts = {"batch": 3, "fp16": False, "seed": 7, "lr_sovits": 0.0002, "text_low_lr_rate": 0.5, "lr_gpt": 0.02}
    p = plan(opts, 8, 50, 8)
    s2 = sovits_config(S2, p, opts, tmp_path, tmp_path / "sov", "start.pth")
    t = s2["train"]
    assert (t["batch_size"], t["fp16_run"], t["seed"], t["learning_rate"], t["text_low_lr_rate"]) == (3, False, 7, 0.0002, 0.5)
    s1 = gpt_config(S1, p, opts, tmp_path, tmp_path / "gpt", "s1.ckpt")
    assert (s1["train"]["batch_size"], s1["train"]["precision"], s1["train"]["seed"], s1["optimizer"]["lr"]) == (3, "32", 7, 0.02)
    assert S2["train"]["learning_rate"] == 0.0001     # the base config is not changed in place


def test_defaults_leave_gpt_sovits_values_alone(tmp_path):
    p = plan({}, 8, 50, 8)
    s2 = sovits_config(S2, p, {}, tmp_path, tmp_path, "x")
    s1 = gpt_config(S1, p, {}, tmp_path, tmp_path, "y")
    assert s2["train"]["learning_rate"] == 0.0001 and s2["train"]["seed"] == 1234 and s2["train"]["fp16_run"]
    assert s1["optimizer"]["lr"] == 0.01 and s1["train"]["precision"] == "16-mixed"


@pytest.mark.skipif(not (GSV / "GPT_SoVITS/configs/s2v2Pro.json").exists(), reason="GPT-SoVITS not installed here")
def test_real_configs_have_every_key_we_set(tmp_path):
    """Each setting must replace a key GPT-SoVITS already reads, not add one it ignores."""
    real_s2 = json.loads((GSV / "GPT_SoVITS/configs/s2v2Pro.json").read_text(encoding="utf-8"))
    real_s1 = yaml.safe_load((GSV / "GPT_SoVITS/configs/s1longer-v2.yaml").read_text(encoding="utf-8"))
    opts = {"fp16": False, "seed": 7, "lr_sovits": 0.0002, "text_low_lr_rate": 0.5, "lr_gpt": 0.02}
    p = plan(opts, 8, 50, 8)
    s2 = sovits_config(real_s2, p, opts, tmp_path, tmp_path, "x")
    s1 = gpt_config(real_s1, p, opts, tmp_path, tmp_path, "y")
    for k in ("learning_rate", "text_low_lr_rate", "seed", "fp16_run", "batch_size", "epochs"):
        assert k in real_s2["train"] and s2["train"][k] != real_s2["train"][k] or k in ("epochs",)
    for k in ("seed", "precision", "batch_size", "epochs"):
        assert k in real_s1["train"]
    assert "lr" in real_s1["optimizer"] and s1["optimizer"]["lr"] == 0.02


def test_gpt_progress_moves_within_epochs_and_a_slowdown_is_reported(capsys):
    from server.workers.gsv_train import ALLOC_CONF, GptWatch, Runner
    assert "garbage_collection_threshold" in ALLOC_CONF
    r = Runner("root", "py", {})
    now = [0.0]
    w = GptWatch(r, 15, clock=lambda: now[0])
    bar = "Epoch {e}: {p}%|###| {i}/53 [00:10<00:20, v_num=0, total_loss_step=1800.0, top_3_acc_step=0.40]"
    for e, minutes in enumerate([0.5, 0.5, 0.6, 4.0, 4.5]):   # epochs 0-2 quick, then four times slower
        for i in (10, 40, 53):
            assert w.line(bar.format(e=e, p=i * 100 // 53, i=i))
            now[0] += minutes * 60 / 3
            if e == 1 and i == 10:
                assert abs(w.pos - (1 + 10 / 53)) < 1e-9 and r.note == ""   # the bar moves inside an epoch
    assert w.line(bar.format(e=5, p=1, i=1))
    assert "느려졌습니다" in r.note
    out = capsys.readouterr().out
    assert out.count("0.5분에서 4.0분으로") == 1 and "GPT 1/15회: 오차 1800.0, 정확도 40.0%" in out
    assert not w.line("Validation DataLoader 0: 100%")
