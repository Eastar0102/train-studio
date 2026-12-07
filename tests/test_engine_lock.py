"""Two sentences asked for at once (e.g. the user listens while the automatic check runs) must each be
read with their own checkpoint: loading weights and speaking never interleave."""
import threading
import time

from server import engines


def test_speaking_is_one_at_a_time(tmp_path, monkeypatch):
    calls = []

    def fake_get(self, path, params, timeout=300):
        calls.append((threading.current_thread().name, path, params.get("weights_path")))
        time.sleep(0.02)
        return b"RIFF"

    monkeypatch.setattr(engines.GPTSoVITS, "_get", fake_get)
    monkeypatch.setattr(engines.GPTSoVITS, "_ensure_server", lambda self, s: None)
    monkeypatch.setattr(engines.config, "load_settings",
                        lambda: {"engines": {"gpt_sovits": {"path": str(tmp_path)}}, "language": "ko"})
    eng = engines.GPTSoVITS()
    engines.GPTSoVITS._loaded = {}
    model = {"ref": {"path": "r.wav", "text": "x"}, "weights": []}

    def speak(name, w):
        ck = tmp_path / f"{name}.json"
        ck.write_text(f'{{"sovits": "{w}_s", "gpt": "{w}_g"}}', encoding="utf-8")
        eng.synth(model, "안녕", {"checkpoint": name, "checkpoints": [{"name": name, "path": str(ck)}]},
                  tmp_path / f"{name}.wav")

    ts = [threading.Thread(target=speak, args=(f"c{i}", f"w{i}"), name=f"t{i}") for i in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    # each thread's calls (load weights..., speak) form one unbroken run
    runs = [calls[0][0]]
    for c in calls[1:]:
        if c[0] != runs[-1]:
            runs.append(c[0])
    assert len(runs) == 4, calls
