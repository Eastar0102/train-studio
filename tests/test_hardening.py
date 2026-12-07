"""Requests from other web pages are refused, and a restart cleans up what the last run left mid-flight."""
import json

import requests

from conftest import start_server


def test_other_sites_cannot_use_the_api(server):
    port = server.rsplit(":", 1)[1]
    # a page on another site posting to us (form or fetch): refused
    r = requests.post(f"{server}/api/datasets", json={"name": "x"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = requests.post(f"{server}/api/datasets", json={"name": "x"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    # DNS rebinding: our address reached under someone else's host name
    r = requests.get(f"{server}/api/models", headers={"Host": f"evil.example:{port}"})
    assert r.status_code == 403
    # the app's own window and its workers
    r = requests.get(f"{server}/api/models", headers={"Origin": f"http://127.0.0.1:{port}"})
    assert r.status_code == 200
    assert requests.get(f"{server}/api/models").status_code == 200
    assert requests.get(f"{server}/api/models", headers={"Host": f"localhost:{port}"}).status_code == 200


def test_restart_clears_work_left_running(tmp_path):
    (tmp_path / "jobs").mkdir()
    (tmp_path / "models" / "m1").mkdir(parents=True)
    (tmp_path / "jobs" / "job-old.json").write_text(json.dumps({"id": "job-old", "status": "running"}),
                                                     encoding="utf-8")
    (tmp_path / "models" / "m1" / "model.json").write_text(json.dumps(
        {"id": "m1", "name": "옛 모델", "engine": "demo", "status": "training", "source": "train",
         "job_id": "job-old", "eval_job": "job-old", "checkpoints": []}), encoding="utf-8")
    url, proc = start_server(tmp_path)
    try:
        m = requests.get(f"{url}/api/models/m1").json()
        assert m["status"] == "interrupted"
        assert m["eval_job"] is None and m["evaluation"]["error"]
        assert requests.get(f"{url}/api/jobs/job-old").json()["status"] == "failed"
        # nothing is "busy" any more: the model can be deleted
        assert requests.delete(f"{url}/api/models/m1").ok
    finally:
        proc.kill()
        proc.wait()
