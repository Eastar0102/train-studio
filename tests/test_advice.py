import math

from server.advice import recommend, still_improving

FALLING = [[i, 30 - 10 * (1 - math.exp(-i / 20))] for i in range(80)]
FLAT = [[i, 25 + 0.1 * math.sin(i)] for i in range(80)]


def model(metrics, **extra):
    return {"train_sec": 120, "report": {"settings": {"epochs_sovits": 4, "epochs_gpt": 8}, "metrics": metrics}, **extra}


def ev(points):
    rows = [{"name": "base", "cer": 0.05, "sim": 0.6}] + [{"name": n, "cer": c, "sim": s} for n, c, s in points]
    return {"rows": rows, "sentences": ["a", "b", "c"]}


def test_overtrained_points_back_to_earlier_checkpoint():
    r = recommend(ev([("음색 2/4회", 0.03, 0.80), ("음색 4/4회", 0.03, 0.82), ("말투 4/8회", 0.04, 0.86),
                      ("최종", 0.12, 0.80)]), model({"gpt_loss": FLAT}), {"rec_min": 10})
    assert r["kind"] == "earlier" and r["best"] == "말투 4/8회"
    assert r["suggest_epochs"] == 2   # 4 of 8 GPT epochs ~ 2 of 4 SoVITS epochs


def test_still_improving_suggests_more():
    r = recommend(ev([("음색 2/4회", 0.05, 0.70), ("음색 4/4회", 0.04, 0.74), ("말투 4/8회", 0.04, 0.78),
                      ("최종", 0.03, 0.82)]), model({"gpt_loss": FALLING}), {})
    assert r["kind"] == "more" and r["suggest_epochs"] == 2


def test_falling_loss_but_flat_scores_is_not_more():
    # training loss keeps dropping, unseen-sentence scores do not: memorising, not learning
    r = recommend(ev([("음색 2/4회", 0.0, 0.855), ("음색 4/4회", 0.0, 0.884), ("말투 2/8회", 0.0, 0.877),
                      ("말투 4/8회", 0.0, 0.879), ("최종", 0.0, 0.881)]), model({"gpt_loss": FALLING}), {})
    assert r["kind"] == "done" and r["best"] == "최종"


def test_noise_sized_differences_keep_final():
    r = recommend(ev([("a", 0.0, 0.857), ("b", 0.01, 0.8765), ("최종", 0.0, 0.8658)]), model({"gpt_loss": FLAT}), {})
    assert r["best"] == "최종" and r["kind"] == "done"


def test_continued_model_gets_no_epoch_count():
    r = recommend(ev([("말투 2/4회", 0.0, 0.90), ("최종", 0.1, 0.80)]), model({}, continued_from={"id": "x"}), {})
    assert r["kind"] == "earlier" and r["suggest_epochs"] is None


def test_small_data_note():
    r = recommend(ev([("최종", 0.0, 0.8)]), model({}), {"rec_min": 10})
    assert any("권장" in n for n in r["notes"])


def test_trend_detection():
    assert still_improving({"loss": FALLING})["loss"] is True
    assert still_improving({"loss": FLAT})["loss"] is False
    assert still_improving({"acc": [[i, 0.2 + i / 100] for i in range(40)]})["acc"] is True
