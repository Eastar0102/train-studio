"""A stopped training carries on from its last save, in the same model, with the same settings."""
import time

import requests

from conftest import start_server
from test_api import make_prepared_dataset, wait_job


def test_stopped_training_resumes_from_last_save(tmp_path):
    url, proc = start_server(tmp_path, STUDIO_DEMO_STEP="0.03")   # ~6 s per run: time to stop it midway
    try:
        ds = make_prepared_dataset(url, tmp_path)
        r = requests.post(f"{url}/api/train", json={"name": "이어서", "engine": "demo", "dataset_ids": [ds],
                                                   "mode": "train", "options": {"epochs": 5, "batch": 3}}).json()
        mid, jid = r["model"]["id"], r["job"]["id"]
        for _ in range(200):
            if len(requests.get(f"{url}/api/jobs/{jid}").json()["checkpoints"]) >= 2:
                break
            time.sleep(0.05)
        requests.post(f"{url}/api/jobs/{jid}/cancel")
        assert wait_job(url, jid)["status"] == "canceled"
        for _ in range(100):   # the job ends a moment before its model file is updated
            m = requests.get(f"{url}/api/models/{mid}").json()
            if m["status"] != "training":
                break
            time.sleep(0.05)
        assert m["status"] == "canceled"

        assert requests.post(f"{url}/api/models/{mid}/resume").ok
        m = requests.get(f"{url}/api/models/{mid}").json()
        assert m["status"] == "training" and m["resumed"] == 1
        job = wait_job(url, m["job_id"])
        assert job["status"] == "done"
        assert [c["name"] for c in job["checkpoints"]] == ["25%", "50%", "75%", "최종"]
        assert any("이어서 합니다" in line for line in job["log_tail"])
        assert job["info"]["epochs"] == 5 and job["info"]["batch"] == 3     # same settings as the first run
        for _ in range(100):
            m = requests.get(f"{url}/api/models/{mid}").json()
            if m["status"] == "ready":
                break
            time.sleep(0.1)
        assert m["status"] == "ready"

        # a finished model cannot be resumed
        assert requests.post(f"{url}/api/models/{mid}/resume").status_code == 400
    finally:
        proc.kill()
        proc.wait()


def test_a_training_canceled_while_waiting_does_not_stay_training(tmp_path):
    url, proc = start_server(tmp_path, STUDIO_DEMO_STEP="0.03")
    try:
        ds = make_prepared_dataset(url, tmp_path)
        body = {"engine": "demo", "dataset_ids": [ds], "mode": "train", "options": {"epochs": 5}}
        first = requests.post(f"{url}/api/train", json={**body, "name": "먼저"}).json()
        second = requests.post(f"{url}/api/train", json={**body, "name": "기다림"}).json()
        assert requests.get(f"{url}/api/jobs/{second['job']['id']}").json()["status"] == "queued"
        requests.post(f"{url}/api/jobs/{second['job']['id']}/cancel")
        m = requests.get(f"{url}/api/models/{second['model']['id']}").json()
        assert m["status"] == "canceled"                                  # not stuck as ‘training’
        assert requests.delete(f"{url}/api/models/{m['id']}").ok          # so it can be deleted (or resumed)
        requests.post(f"{url}/api/jobs/{first['job']['id']}/cancel")
        assert wait_job(url, first["job"]["id"])["status"] == "canceled"

        # recordings cannot be added while a dataset is being cut and transcribed (they would be left out)
        f = tmp_path / "datasets" / ds / "dataset.json"
        f.write_text(f.read_text(encoding="utf-8").replace('"prepared"', '"preparing"'), encoding="utf-8")
        r = requests.post(f"{url}/api/datasets/{ds}/files", files=[("files", ("a.wav", b"RIFF"))])
        assert r.status_code == 409
    finally:
        proc.kill()
        proc.wait()
