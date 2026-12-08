"""What the window remembers between launches (kept in settings.json, replaced whole) and the short list of
running jobs shown under the menu."""
import requests

from conftest import start_server


def test_ui_prefs_are_kept_and_replaced_whole(tmp_path):
    url, proc = start_server(tmp_path)
    try:
        assert "ui" not in requests.get(f"{url}/api/settings").json()
        first = {"view": "llm", "llm_model": "qwen3_4b", "opts": {"xtts": {"lr": 0.001, "batch": 4}}}
        assert requests.put(f"{url}/api/settings/ui", json=first).json() == first
        # a setting put back to automatic is gone, not merged back in
        second = {"view": "tts", "opts": {"xtts": {"batch": 4}}}
        requests.put(f"{url}/api/settings/ui", json=second)
        s = requests.get(f"{url}/api/settings").json()
        assert s["ui"] == second and s["language"] == "ko"       # the other settings are untouched
        assert requests.get(f"{url}/api/jobs?active=1").json() == []
    finally:
        proc.kill()
        proc.wait()
