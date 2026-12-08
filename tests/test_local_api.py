"""The local API other programs use: list ready models, speak by name or id, refuse other web sites."""
import time

import requests

from test_api import make_prepared_dataset, wait_job


def test_speak_from_another_program(server, home):
    ds = make_prepared_dataset(server, home)
    r = requests.post(f"{server}/api/train", json={"name": "API 목소리", "engine": "demo", "dataset_ids": [ds],
                                                   "mode": "train"}).json()
    wait_job(server, r["job"]["id"])
    for _ in range(100):
        ms = {m["name"]: m for m in requests.get(f"{server}/v1/models").json()}
        if "API 목소리" in ms:
            break
        time.sleep(0.1)   # the job ends a moment before its model is marked ready
    m = ms["API 목소리"]
    assert m["checkpoint"] == "최종" and m["checkpoints"][-1] == "최종"

    by_name = requests.post(f"{server}/v1/tts", json={"model": "API 목소리", "text": "안녕하세요"})
    assert by_name.ok and by_name.headers["content-type"] == "audio/wav" and by_name.content[:4] == b"RIFF"
    by_id = requests.get(f"{server}/v1/tts", params={"model": m["id"], "text": "반가워요", "checkpoint": "25%"})
    assert by_id.ok and by_id.content[:4] == b"RIFF"

    assert requests.post(f"{server}/v1/tts", json={"model": "없는 모델", "text": "x"}).status_code == 404
    # two models with one name: ask for the id instead of guessing
    r2 = requests.post(f"{server}/api/train", json={"name": "API 목소리", "engine": "demo", "dataset_ids": [ds],
                                                    "mode": "clone"}).json()
    amb = requests.post(f"{server}/v1/tts", json={"model": "API 목소리", "text": "x"})
    assert amb.status_code == 409 and r2["model"]["id"] in amb.json()["detail"]
    assert requests.post(f"{server}/v1/tts", json={"model": m["id"], "text": "  "}).status_code == 400
    # a page on another site must not be able to make the studio speak
    assert requests.post(f"{server}/v1/tts", json={"model": m["id"], "text": "x"},
                         headers={"Origin": "https://evil.example"}).status_code == 403
