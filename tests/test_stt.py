"""STT tab: the pieces of Whisper fine-tuning that run without a GPU or a model download,
and the server rules around STT models (no speaking, using one for data preparation, tidying)."""
import json
import time

import requests

from conftest import start_server
from server.workers import stt_train as w
from test_api import make_prepared_dataset


def test_error_rate_ignores_spaces_punctuation_and_case():
    assert w.norm_text("안녕, 하세요! ABC") == "안녕하세요abc"
    assert w.cer(["안녕하세요"], ["안녕 하세요."]) == 0
    assert w.cer(["가나다라"], ["가나다마"]) == 0.25
    assert w.cer(["가나", "다라"], ["가나", ""]) == 0.5      # over all characters, not per sentence
    assert w.edit_distance("kitten", "sitting") == 3


def clip(i, checked=False, dur=4.0, text=None):
    return {"id": f"c{i}", "dataset": "d", "dur": dur, "text": f"문장 {i}" if text is None else text,
            "checked": checked, "path": f"c{i}.wav"}


def test_test_sentences_come_from_checked_clips():
    clips = [clip(i, checked=i < 12) for i in range(60)]
    train, test, ok = w.split(clips, seed=1)
    assert ok and test and all(c["checked"] for c in test)
    assert len(test) == 3                                  # a quarter of 12, at least 3
    assert not {c["id"] for c in train} & {c["id"] for c in test}
    assert len(train) + len(test) == 60
    assert w.split(clips, seed=1)[1] == test                # same seed, same test sentences


def test_split_without_checked_clips_and_with_tiny_data():
    clips = [clip(i) for i in range(50)]
    train, test, ok = w.split(clips, seed=0)
    assert not ok and len(test) == 5 and len(train) == 45
    clips = [clip(0), clip(1, dur=40), clip(2, text=""), clip(3)]   # too long and empty ones are left out
    train, test, ok = w.split(clips)
    assert [c["id"] for c in train] == ["c0", "c3"] and train == test


def test_plan_fits_batch_to_gpu_and_data():
    assert w.plan({}, 500, 12)["batch"] == 8
    assert w.plan({}, 500, 8)["batch"] == 4
    assert w.plan({}, 500, 6)["batch"] == 2
    assert w.plan({}, 3, 12)["batch"] == 3
    p = w.plan({"batch": 5, "epochs": 2, "lr": 3e-5, "lora_rank": 8, "seed": 9}, 500, 12)
    assert p == {"epochs": 2, "batch": 5, "lr": 3e-5, "lora_rank": 8, "seed": 9}


def fake_stt_model(home, mid="m-stt", status="ready"):
    """A finished STT model as the worker leaves it (converted folder, two epoch adapters)."""
    d = home / "models" / mid
    (d / "ct2").mkdir(parents=True, exist_ok=True)
    (d / "ct2" / "model.bin").write_bytes(b"x" * 1024)
    cks = []
    for e in (1, 2):
        (d / "ckpt" / f"epoch-{e}").mkdir(parents=True, exist_ok=True)
        (d / "ckpt" / f"epoch-{e}" / "adapter_model.safetensors").write_bytes(b"y" * 2048)
        ck = d / "ckpt" / f"epoch-{e}.json"
        ck.write_text(json.dumps({"adapter": str(d / "ckpt" / f"epoch-{e}" / "adapter_model.safetensors")}), encoding="utf-8")
        cks.append({"name": f"{e}회", "pct": 50 * e, "path": str(ck)})
    (d / "state.pt").write_bytes(b"z")
    m = {"id": mid, "name": "내 받아쓰기", "engine": "whisper", "kind": "stt", "source": "train", "status": status,
         "datasets": [], "created": time.time(), "checkpoints": cks, "preferred": "1회", "weights": []}
    (d / "model.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return mid


def test_stt_server_rules(tmp_path):
    url, proc = start_server(tmp_path)
    try:
        eng = {e["id"]: e for e in requests.get(f"{url}/api/engines").json()}
        assert eng["whisper"]["kind"] == "stt" and eng["gpt_sovits"]["kind"] == "tts"
        assert eng["whisper"]["can_resume"] and any(o["key"] == "lora_rank" for o in eng["whisper"]["options"])

        # a clip a person marked as right is trusted; editing the text counts as checking it
        ds = make_prepared_dataset(url, tmp_path)
        c = requests.patch(f"{url}/api/datasets/{ds}/clips/c0", json={"checked": True}).json()
        assert c["checked"] is True
        c = requests.patch(f"{url}/api/datasets/{ds}/clips/c1", json={"text": "고친 문장"}).json()
        assert c["checked"] is True and c["text"] == "고친 문장"

        # STT models only train from scratch
        for body in ({"mode": "clone"}, {"mode": "train", "base_model_id": "m-x"}):
            r = requests.post(f"{url}/api/train", json={"name": "x", "engine": "whisper", "dataset_ids": [ds], **body})
            assert r.status_code == 400

        mid = fake_stt_model(tmp_path)
        models = requests.get(f"{url}/api/models").json()
        assert models[0]["kind"] == "stt" and models[0]["for_prep"] is False
        assert requests.post(f"{url}/api/models/{mid}/speak", json={"text": "안녕"}).status_code == 400

        # use it for data preparation, then go back to the default
        s = requests.post(f"{url}/api/models/{mid}/use-for-prep", json={"on": True}).json()
        assert s["whisper_model"].endswith("ct2")
        assert requests.get(f"{url}/api/models").json()[0]["for_prep"] is True
        s = requests.post(f"{url}/api/models/{mid}/use-for-prep", json={"on": False}).json()
        assert s["whisper_model"] == "deepdml/faster-whisper-large-v3-turbo-ct2"

        # a TTS model or one not finished cannot transcribe
        tts = requests.post(f"{url}/api/train", json={"name": "t", "engine": "demo", "dataset_ids": [ds], "mode": "clone"}).json()
        r = requests.post(f"{url}/api/stt/transcribe", files={"file": ("a.wav", b"RIFF")}, data={"model_id": tts["model"]["id"]})
        assert r.status_code == 400
        fake_stt_model(tmp_path, "m-half", status="failed")
        (tmp_path / "models" / "m-half" / "ct2" / "model.bin").unlink()
        r = requests.post(f"{url}/api/stt/transcribe", files={"file": ("a.wav", b"RIFF")}, data={"model_id": "m-half"})
        assert r.status_code == 409
        r = requests.post(f"{url}/api/stt/transcribe", files={"file": ("a.txt", b"hi")}, data={"model_id": mid})
        assert r.status_code == 400
        r = requests.post(f"{url}/v1/audio/transcriptions", files={"file": ("a.wav", b"RIFF")}, data={"model": "없는 모델"})
        assert r.status_code == 404

        # tidy keeps the epoch in use and the converted model, and drops the rest with the resume state
        r = requests.post(f"{url}/api/models/{mid}/tidy").json()
        d = tmp_path / "models" / mid
        assert [c["name"] for c in r["model"]["checkpoints"]] == ["1회"]
        assert (d / "ckpt" / "epoch-1").is_dir() and not (d / "ckpt" / "epoch-2").exists()
        assert not (d / "state.pt").exists() and (d / "ct2" / "model.bin").exists()

        # deleting the model that data preparation uses puts the default back
        requests.post(f"{url}/api/models/{mid}/use-for-prep", json={"on": True})
        assert requests.delete(f"{url}/api/models/{mid}").ok
        assert requests.get(f"{url}/api/settings").json()["whisper_model"] == "deepdml/faster-whisper-large-v3-turbo-ct2"
    finally:
        proc.kill()
        proc.wait()
