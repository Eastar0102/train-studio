"""고급 설정: the server keeps only known settings, inside their range, and the worker receives them."""
from server.engines import GPTSoVITS, DemoEngine
from test_api import make_prepared_dataset, wait_job
import requests


def test_clean_options_clamps_and_drops_unknown():
    o = GPTSoVITS().clean_options({"epochs": 999, "epochs_gpt": "0", "batch": "", "fp16": "false",
                                   "lr_sovits": "abc", "rm -rf": 1, "seed": -5})
    assert o == {"epochs": 50, "epochs_gpt": 0, "fp16": False, "seed": 0}


def test_empty_means_automatic_but_epochs_has_a_default():
    assert GPTSoVITS().clean_options({}) == {"epochs": 8}
    assert DemoEngine().clean_options(None) == {"epochs": 8}


def test_engines_describe_their_options(server):
    engines = {e["id"]: e for e in requests.get(f"{server}/api/engines").json()}
    keys = [o["key"] for o in engines["gpt_sovits"]["options"]]
    assert keys[0] == "epochs" and {"batch", "fp16", "lr_gpt", "seed", "epochs_gpt"} <= set(keys)


def test_options_reach_the_worker(server, home):
    ds = make_prepared_dataset(server, home)
    r = requests.post(f"{server}/api/train", json={"name": "설정", "engine": "demo", "dataset_ids": [ds], "mode": "train",
                                                   "epochs": 8, "options": {"epochs": 3, "batch": 99, "evil": 1}}).json()
    assert r["model"]["options"] == {"epochs": 3, "batch": 32}
    job = wait_job(server, r["job"]["id"])
    assert job["status"] == "done"
    assert job["info"]["epochs"] == 3 and job["info"]["batch"] == 32 and job["info"]["changed"] == ["batch"]
