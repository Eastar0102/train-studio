"""Worker: keeps an LLM loaded and answers on request, word by word. Runs in the LLM environment.

python -m server.workers.llm_serve
env LLM_FILES (the base model's folder)

One request per line on stdin (protocol: serve_loop.py), with the conversation instead of a sentence:
  {"id": 1, "messages": [{"role": "user", "content": "..."}], "system": "...", "adapter": null | "<ckpt dir>",
   "max_new_tokens": 400, "temperature": 0.7}
While it writes:  @@{"id": 1, "delta": "다음 글자들"}
At the end:       @@{"id": 1, "ok": true, "text": "...", "tokens": 42, "took": 3.1}
"""
import threading
import time
from contextlib import nullcontext

from server.workers.llm_common import files, generate, load
from server.workers.serve_loop import reply, serve


def main():
    import torch

    def boot():
        gpu = torch.cuda.is_available()
        tok, model = load(files(), gpu=gpu)
        return {"tok": tok, "model": model, "adapters": {}}, "GPU" if gpu else "CPU"

    def answer(st, req):
        from peft import PeftModel
        from transformers import TextIteratorStreamer
        tok, path = st["tok"], req.get("adapter")
        if path:
            name = st["adapters"].get(path)
            if name is None:
                name = st["adapters"][path] = f"a{len(st['adapters'])}"
                if isinstance(st["model"], PeftModel):
                    st["model"].load_adapter(path, adapter_name=name)
                else:
                    st["model"] = PeftModel.from_pretrained(st["model"], path, adapter_name=name)
            st["model"].set_adapter(name)
            ctx = nullcontext()
        else:
            ctx = st["model"].disable_adapter() if isinstance(st["model"], PeftModel) else nullcontext()
        streamer = TextIteratorStreamer(tok, skip_prompt=True, skip_special_tokens=True)
        out, t0 = {}, time.time()

        def run():
            with ctx:
                try:
                    out["text"], out["tokens"] = generate(
                        tok, st["model"], req["messages"], req.get("system") or "",
                        max_new=int(req.get("max_new_tokens") or 400), temperature=float(req.get("temperature", 0.7)),
                        streamer=streamer)
                except Exception as e:   # the streamer must still end, or the loop below waits forever
                    out["error"] = e
                    streamer.end()

        th = threading.Thread(target=run, daemon=True)
        th.start()
        for piece in streamer:
            if piece:
                reply(id=req["id"], delta=piece)
        th.join()
        if "error" in out:
            raise out["error"]
        return {"text": out["text"], "tokens": out["tokens"], "took": round(time.time() - t0, 1)}

    serve(boot, answer)


if __name__ == "__main__":
    main()
