"""Shared fixtures. The API tests start the real server in its own process, with its own data
folder, so they exercise the same code path as the app (workers, job queue, callbacks)."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def home(tmp_path_factory):
    return tmp_path_factory.mktemp("studio-home")


def start_server(home, **extra_env):
    """Run the app on a free port with the given data folder. Returns (url, process)."""
    port = free_port()
    env = dict(os.environ, STUDIO_HOME=str(home), STUDIO_DEMO_FAST="1", STUDIO_NO_REVEAL="1",
               PYTHONIOENCODING="utf-8", **extra_env)
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--host", "127.0.0.1",
                             "--port", str(port)], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            requests.get(url + "/api/engines", timeout=1)
            return url, proc
        except requests.RequestException:
            time.sleep(0.2)
    proc.kill()
    pytest.fail("server did not start")


@pytest.fixture(scope="session")
def server(home):
    url, proc = start_server(home)
    yield url
    proc.kill()
    proc.wait()
