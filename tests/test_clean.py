"""Recording cleanup is an option of preparing; without GPT-SoVITS it says what to do instead of failing later."""
import requests

from test_api import make_prepared_dataset


def with_upload(server, home):
    ds = make_prepared_dataset(server, home)
    wav = (home / "datasets" / ds / "clips" / "c0.wav").read_bytes()
    assert requests.post(f"{server}/api/datasets/{ds}/files", files={"files": ("a.wav", wav, "audio/wav")}).ok
    return ds


def test_cleanup_needs_gpt_sovits(server, home):
    ds = with_upload(server, home)
    r = requests.post(f"{server}/api/datasets/{ds}/prepare", json={"clean": ["vocals"]})
    assert r.status_code == 400 and "GPT-SoVITS" in r.json()["detail"]


def test_unknown_cleanup_steps_are_ignored(server, home):
    ds = with_upload(server, home)
    r = requests.post(f"{server}/api/datasets/{ds}/prepare", json={"clean": ["rm -rf"]})
    assert r.ok
    requests.post(f"{server}/api/jobs/{r.json()['id']}/cancel")   # no need to transcribe in tests
