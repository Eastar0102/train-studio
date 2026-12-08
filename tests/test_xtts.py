"""XTTS v2, the first engine connected through the adapter rules (docs/ENGINES.md): what it asks the
user to get first, its own environment, the training plan, and speaking through its process."""
import json
import sys

import pytest

from server import config, envs, model_files
from server.engines import ENGINES, XTTS
from server.workers.xtts_train import plan


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", tmp_path)
    return tmp_path


def test_not_ready_until_files_and_environment_are_in(home):
    e = ENGINES["xtts"]
    info = e.info(config.load_settings())
    assert not info["ready"] and not info["planned"] and not info["can_train"]
    assert [t["what"] for t in info["todo"]] == ["files", "env"]
    assert info["files"] == info["env"] == "xtts"

    # the downloaded files, as hf_download leaves them
    d = model_files.folder("xtts")
    d.mkdir(parents=True)
    (d / "model.pth").write_bytes(b"x" * 10)
    (d / "manifest.json").write_text(json.dumps({"files": [{"path": "model.pth", "size": 10}]}), encoding="utf-8")
    assert [t["what"] for t in e.todo()] == ["env"]

    # an environment made from an older spec does not count
    py = envs.python("xtts")
    py.parent.mkdir(parents=True)
    py.write_bytes(b"")
    (envs.folder("xtts") / "studio-env.json").write_text(json.dumps({"spec": "old"}), encoding="utf-8")
    assert envs.state("xtts") == "partial"
    (envs.folder("xtts") / "studio-env.json").write_text(json.dumps({"spec": envs.spec_hash("xtts")}), encoding="utf-8")
    assert envs.state("xtts") == "ready"
    info = e.info(config.load_settings())
    assert info["ready"] and info["can_train"] and info["can_clone"] and info["todo"] == []

    spec = e.train_job(home / "m", home / "m" / "train_clips.json", {"options": {"epochs": 2}})
    assert spec["python"] == str(py) and spec["args"][:2] == ["-m", "server.workers.xtts_train"]
    assert spec["env"]["XTTS_FILES"] == str(d) and json.loads(spec["env"]["STUDIO_TRAIN_OPTS"]) == {"epochs": 2}


def test_environment_spec_pins_every_package():
    for spec in envs.SPECS.values():
        for step in spec["steps"]:
            for pkg in step["packages"]:
                assert any(op in pkg for op in ("==", ">=")), pkg
    assert "torch==" in " ".join(envs.public("xtts")["packages"])


def test_training_plan():
    p = plan({}, 100, 12)
    assert p["batch"] == 2 and p["accum"] == 2 and p["epochs"] == 6 and p["lr"] == 5e-6
    assert p["save_at"] == [2, 4, 6] and p["eval_n"] == 10
    assert plan({}, 100, 8)["batch"] == 1 and plan({}, 100, 24)["batch"] == 4
    p = plan({"epochs": 2, "saves": 5, "batch": 3}, 8, 12)
    assert p["save_at"] == [1, 2] and p["batch"] == 3 and p["accum"] == 1
    assert p["eval_n"] == 0     # too few clips to hold some back


def test_speaking_goes_through_one_process(home, tmp_path, monkeypatch):
    import soundfile as sf
    monkeypatch.setattr(XTTS, "todo", lambda self: [])
    monkeypatch.setattr(XTTS, "serve_module", "tests.fake_xtts_serve")
    monkeypatch.setattr(envs, "python", lambda eid: sys.executable)
    e = ENGINES["xtts"]
    ref = tmp_path / "ref.wav"
    sf.write(str(ref), [0.0] * 24000, 24000)
    cks = [{"name": "2회", "path": "a.safetensors"}, {"name": "4회", "path": "b.safetensors"}]
    model = {"ref": {"path": str(ref), "text": "안녕"}}
    try:
        e.synth(model, "기본 모델로", {"checkpoint": "base", "checkpoints": cks}, tmp_path / "base.wav")
        first = e._proc
        e.synth(model, "고른 체크포인트로", {"checkpoint": "2회", "checkpoints": cks}, tmp_path / "two.wav")
        e.synth(model, "고르지 않으면 마지막 것", {"checkpoint": None, "checkpoints": cks}, tmp_path / "last.wav")
        assert e._proc is first          # stays loaded between sentences
        sent = {n: json.loads((tmp_path / f"{n}.wav.json").read_text(encoding="utf-8")) for n in ("base", "two", "last")}
        assert sent["base"]["ckpt"] is None and sent["two"]["ckpt"] == "a.safetensors" and sent["last"]["ckpt"] == "b.safetensors"
        assert sent["two"]["ref"] == [str(ref)] and sent["two"]["lang"] == "ko"
        with pytest.raises(RuntimeError, match="broken sentence"):
            e.synth(model, "boom", {}, tmp_path / "x.wav")
        e.before_train()                  # a training job frees the GPU
        assert e._proc is None and first.poll() is not None
        with pytest.raises(RuntimeError, match="참고할 목소리"):
            e.synth({}, "참고 없음", {}, tmp_path / "y.wav")
    finally:
        e.stop_server()


def test_environment_api(tmp_path):
    import requests
    from conftest import start_server
    url, proc = start_server(tmp_path, STUDIO_HF_BASE="http://127.0.0.1:9", PIP_NO_INDEX="1")   # nothing may download
    try:
        envs_ = requests.get(url + "/api/envs").json()
        assert [v["id"] for v in envs_] == ["xtts", "f5_tts", "cosyvoice2", "llm"]
        assert all(v["state"] == "none" and v["job"] is None for v in envs_)
        assert envs_[2]["sources"][0]["name"] == "CosyVoice"
        assert requests.post(url + "/api/envs/nope/install").status_code == 404
        assert requests.delete(url + "/api/envs/xtts").json()["ok"]
        eng = next(e for e in requests.get(url + "/api/engines").json() if e["id"] == "xtts")
        assert not eng["ready"] and [t["what"] for t in eng["todo"]] == ["files", "env"]
        assert {"xtts", "f5_tts", "cosyvoice2"} <= {f["id"] for f in requests.get(url + "/api/model-files").json()}
        # one button gets a model ready: here the hub is unreachable, so the jobs start and then fail
        r = requests.post(url + "/api/engines/f5_tts/prepare")
        assert r.status_code == 200 and [j["kind"] for j in r.json()["jobs"]] == ["download", "install"], r.text
        assert requests.post(url + "/api/engines/f5_tts/prepare").json()["jobs"][0]["id"] == r.json()["jobs"][0]["id"]
        for j in r.json()["jobs"]:
            requests.post(f"{url}/api/jobs/{j['id']}/cancel")
        assert requests.post(url + "/api/engines/demo/prepare").status_code == 400
        r = requests.post(url + "/api/train", json={"engine": "xtts", "name": "x", "dataset_ids": [], "mode": "clone"})
        assert r.status_code == 400
    finally:
        proc.kill()
        proc.wait()


def test_switching_models_keeps_one_on_the_gpu(home, tmp_path, monkeypatch):
    import soundfile as sf
    from server.engines import CosyVoice2, F5TTS
    for cls in (XTTS, CosyVoice2, F5TTS):
        monkeypatch.setattr(cls, "todo", lambda self: [])
        monkeypatch.setattr(cls, "serve_module", "tests.fake_xtts_serve")
    monkeypatch.setattr(envs, "python", lambda eid: sys.executable)
    ref = tmp_path / "ref.wav"
    sf.write(str(ref), [0.0] * 24000, 24000)
    model = {"ref": {"path": str(ref), "text": "안녕"}}
    x, c, f = ENGINES["xtts"], ENGINES["cosyvoice2"], ENGINES["f5_tts"]
    try:
        x.synth(model, "하나", {}, tmp_path / "1.wav")
        assert x.holds_gpu()
        c.synth(model, "둘", {}, tmp_path / "2.wav")
        assert c.holds_gpu() and not x.holds_gpu()
        f.synth(model, "셋", {}, tmp_path / "3.wav")
        assert f.holds_gpu() and not c.holds_gpu() and not x.holds_gpu()
        kept = f._proc
        f.synth(model, "넷", {}, tmp_path / "4.wav")
        assert f._proc is kept           # the same model keeps its process
    finally:
        for e in (x, c, f):
            e.stop_server()
