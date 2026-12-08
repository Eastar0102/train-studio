"""Stand-in for server/workers/xtts_serve.py: same line protocol, writes a tone instead of speech.
The tone's pitch tells the test which checkpoint was asked for."""
import json
import sys

import numpy as np
import soundfile as sf

print("loading (fake)", flush=True)
print("@@" + json.dumps({"id": 0, "ok": True, "ready": True, "device": "CPU"}), flush=True)
for line in sys.stdin:
    req = json.loads(line)
    if req["text"] == "boom":
        print("@@" + json.dumps({"id": req["id"], "ok": False, "error": "broken sentence"}), flush=True)
        continue
    f0 = 200 if req["ckpt"] is None else 400
    t = np.arange(int(24000 * 0.5)) / 24000
    sf.write(req["out"], (0.2 * np.sin(2 * np.pi * f0 * t)).astype(np.float32), 24000)
    with open(req["out"] + ".json", "w", encoding="utf-8") as f:
        json.dump(req, f, ensure_ascii=False)
    print("@@" + json.dumps({"id": req["id"], "ok": True, "sec": 0.5}), flush=True)
