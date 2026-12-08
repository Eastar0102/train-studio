"""Stand-in for server/workers/llm_serve.py: same line protocol, echoes instead of thinking.
The answer says which adapter and system instruction it was asked with, so the test can check them."""
import json
import sys

print("loading (fake)", flush=True)
print("@@" + json.dumps({"id": 0, "ok": True, "ready": True, "device": "CPU"}), flush=True)
for line in sys.stdin:
    req = json.loads(line)
    last = req["messages"][-1]["content"]
    if last == "boom":
        print("@@" + json.dumps({"id": req["id"], "ok": False, "error": "broken"}), flush=True)
        continue
    words = ["답:", last, "|", str(req.get("adapter") is not None), "|", req.get("system") or "-"]
    for w in words:
        print("@@" + json.dumps({"id": req["id"], "delta": w + " "}, ensure_ascii=False), flush=True)
    print("@@" + json.dumps({"id": req["id"], "ok": True, "text": " ".join(words), "tokens": len(words),
                             "took": 0.1, "device": "CPU"}, ensure_ascii=False), flush=True)
