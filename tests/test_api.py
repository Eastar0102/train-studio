"""End to end through the HTTP API with the demo engine: data -> train -> report -> checkpoint
check -> recommendation -> default checkpoint -> tidy -> delete."""
import json
import time

import numpy as np
import requests
import soundfile as sf


def wait_job(url, jid, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        j = requests.get(f"{url}/api/jobs/{jid}").json()
        if j["status"] in ("done", "failed", "canceled"):
            return j
        time.sleep(0.3)
    raise AssertionError("job did not finish")


def make_prepared_dataset(url, home):
    """Create a dataset and fill in clips as if the Whisper step had run (no model download in tests)."""
    ds = requests.post(f"{url}/api/datasets", json={"name": "테스트"}).json()
    d = home / "datasets" / ds["id"]
    (d / "clips").mkdir(parents=True, exist_ok=True)
    clips = []
    for i in range(6):
        sr = 24000
        t = np.arange(int(sr * 4)) / sr
        sf.write(str(d / "clips" / f"c{i}.wav"), (0.2 * np.sin(2 * np.pi * (150 + 10 * i) * t)).astype(np.float32), sr)
        clips.append({"id": f"c{i}", "src": "x.wav", "label": f"x · {i}", "start": 0, "end": 4, "dur": 4.0,
                      "text": f"테스트 문장 {i}번이에요.", "flags": [], "snr": 30, "score": -0.1, "include": True})
    (d / "clips.json").write_text(json.dumps(clips, ensure_ascii=False), encoding="utf-8")
    meta = json.loads((d / "dataset.json").read_text(encoding="utf-8"))
    meta.update(status="prepared", clip_count=6, used_sec=24.0)
    (d / "dataset.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return ds["id"]


def test_demo_training_flow(server, home):
    ds = make_prepared_dataset(server, home)
    r = requests.post(f"{server}/api/train", json={"name": "데모", "engine": "demo", "dataset_ids": [ds],
                                                   "mode": "train", "epochs": 4}).json()
    mid = r["model"]["id"]
    job = wait_job(server, r["job"]["id"])
    assert job["status"] == "done"
    assert [c["name"] for c in job["checkpoints"]] == ["25%", "50%", "75%", "최종"]
    assert job["metrics"]["loss"] and job["info"]["epochs"] == 4

    # report is written when the job ends; the checkpoint check starts right after
    for _ in range(200):
        m = requests.get(f"{server}/api/models/{mid}").json()
        if (m.get("evaluation") or {}).get("advice"):
            break
        time.sleep(0.3)
    rep = m["report"]
    assert rep["status"] == "done" and rep["summary"]["loss"]["last"] < rep["summary"]["loss"]["first"]
    assert [row["name"] for row in m["evaluation"]["rows"]] == ["base", "25%", "50%", "75%", "최종"]
    assert m["evaluation"]["advice"]["kind"] in ("more", "done", "earlier")

    # speaking follows the chosen default checkpoint
    assert requests.post(f"{server}/api/models/{mid}/speak", json={"text": "안녕"}).json()["checkpoint"] is None
    assert requests.patch(f"{server}/api/models/{mid}", json={"preferred": "50%"}).ok
    assert requests.post(f"{server}/api/models/{mid}/speak", json={"text": "안녕"}).json()["checkpoint"] == "50%"
    assert requests.patch(f"{server}/api/models/{mid}", json={"preferred": "없는것"}).status_code == 400

    # continuing makes a new model that remembers where it came from
    c = requests.post(f"{server}/api/train", json={"name": "이어서", "engine": "demo", "dataset_ids": [ds],
                                                   "mode": "train", "epochs": 2, "base_model_id": mid}).json()
    assert c["model"]["continued_from"] == {"id": mid, "name": "데모", "checkpoint": "50%"}
    wait_job(server, c["job"]["id"])

    # tidy keeps what is in use and what was recommended
    t = requests.post(f"{server}/api/models/{mid}/tidy")
    for _ in range(50):   # the continued model's check may still be running; tidy waits for none of ours
        if t.status_code != 409:
            break
        time.sleep(0.3)
        t = requests.post(f"{server}/api/models/{mid}/tidy")
    kept = [ck["name"] for ck in t.json()["model"]["checkpoints"]]
    assert "50%" in kept and len(kept) <= 2

    assert requests.post(f"{server}/api/models/{mid}/export", json={}).status_code == 400   # demo has no files
    for target in (c["model"]["id"], mid):
        for _ in range(50):
            d = requests.delete(f"{server}/api/models/{target}")
            if d.status_code != 409:
                break
            time.sleep(0.3)
        assert d.ok
    assert not (home / "models" / mid).exists()


def test_bad_ids_do_not_escape_the_data_folder(server):
    assert requests.get(f"{server}/api/models/..%2F..%2Fsettings").status_code == 404
    assert requests.get(f"{server}/api/outputs/x/..%2F..%2Fsettings.json").status_code == 404


def test_deleting_data_keeps_models_working(server, home):
    ds = make_prepared_dataset(server, home)
    r = requests.post(f"{server}/api/train", json={"name": "데이터 삭제 후", "engine": "demo", "dataset_ids": [ds],
                                                   "mode": "train", "epochs": 2}).json()
    mid = r["model"]["id"]
    wait_job(server, r["job"]["id"])
    for _ in range(100):   # let the checkpoint check finish; deleting waits for nothing of ours
        m = requests.get(f"{server}/api/models/{mid}").json()
        if m.get("evaluation"):
            break
        time.sleep(0.3)
    listed = next(d for d in requests.get(f"{server}/api/datasets").json() if d["id"] == ds)
    assert listed["used_by"] == ["데이터 삭제 후"] and listed["size_mb"] >= 0

    d = requests.delete(f"{server}/api/datasets/{ds}")
    assert d.ok and d.json()["models_kept"] == 1
    assert not (home / "datasets" / ds).exists()
    m = requests.get(f"{server}/api/models/{mid}").json()
    assert m["ref"]["path"].endswith("ref.wav") and (home / "models" / mid / "ref.wav").exists()
    assert requests.post(f"{server}/api/models/{mid}/speak", json={"text": "아직 말할 수 있어요"}).ok
    assert requests.delete(f"{server}/api/datasets/{ds}").status_code == 404
