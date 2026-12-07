"""Small JSON-file store helpers (no database needed)."""
import json
import os
import secrets
import threading
import time
from pathlib import Path


def new_id(prefix=""):
    return prefix + time.strftime("%y%m%d") + "-" + secrets.token_hex(3)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return default


_write_lock = threading.Lock()


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(text, encoding="utf-8")
    with _write_lock:
        for attempt in range(20):  # Windows refuses replace while another process reads the file
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.05 * (attempt + 1))
    tmp.unlink(missing_ok=True)
    raise PermissionError(f"could not write {path}")


def safe_name(name, fallback="file"):
    """Keep a user file name but drop path parts and characters Windows rejects."""
    name = Path(name or "").name
    bad = '<>:"/\\|?*\0'
    name = "".join("_" if c in bad or ord(c) < 32 else c for c in name).strip(" .")
    return name or fallback


def inside(base, path):
    """True when path resolves inside base (blocks ../ tricks)."""
    try:
        Path(path).resolve().relative_to(Path(base).resolve())
        return True
    except ValueError:
        return False
