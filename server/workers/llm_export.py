"""Worker: make one GGUF file of a trained LLM for Ollama and LM Studio. Runs in the LLM environment.

python -m server.workers.llm_export <adapter dir> <out dir> <file name>
env LLM_FILES (the base model's folder), LLM_SYSTEM, LLAMA_CPP (llama.cpp's source, for its converter)

1. The LoRA adapter is folded into the base weights one shard at a time, so memory stays near one shard
   (about 5GB) whatever the model's size; the downloaded files are only read.
2. llama.cpp's converter writes the merged model as GGUF in 8 bits (q8_0: close to the original, about
   half the size), with the chat template inside, which Ollama and LM Studio read.
3. A Modelfile next to it lets Ollama take it in one command (`ollama create`).
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from server.workers.llm_common import emit, fail, files


def layer_key(name):
    """The part of a weight's name that is the same in the file and in the loaded model
    ("model.language_model.layers.3.mlp.up_proj" and "language_model.model.layers.3.mlp.up_proj" alike)."""
    i = name.find("layers.")
    return name[i:] if i >= 0 else name


def deltas(adapter_dir):
    """{layer key: (A, B, scale)} from a PEFT adapter."""
    from safetensors.torch import load_file
    cfg = json.loads((Path(adapter_dir) / "adapter_config.json").read_text(encoding="utf-8"))
    r, alpha = cfg["r"], cfg.get("lora_alpha", cfg["r"])
    scale = alpha / math.sqrt(r) if cfg.get("use_rslora") else alpha / r
    w = load_file(str(Path(adapter_dir) / "adapter_model.safetensors"))
    out = {}
    for k, a in w.items():
        if ".lora_A." not in k:
            continue
        mod = k.split(".lora_A.")[0]
        out[layer_key(mod)] = (a, w[k.replace(".lora_A.", ".lora_B.")], scale)
    return out


def merge(base, adapter_dir, dst):
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file
    lora = deltas(adapter_dir)
    dst.mkdir(parents=True, exist_ok=True)
    for f in base.iterdir():
        if f.is_file() and f.suffix != ".safetensors":
            shutil.copy2(f, dst / f.name)
    shards = sorted(base.glob("*.safetensors"))
    used = set()
    for n, shard in enumerate(shards):
        emit(type="progress", pct=round(5 + 40 * n / len(shards), 1), stage="학습한 부분을 합치는 중")
        out = {}
        with safe_open(str(shard), framework="pt") as fh:
            meta = fh.metadata() or {}
            for k in fh.keys():
                t = fh.get_tensor(k)
                lk = layer_key(k[:-len(".weight")]) if k.endswith(".weight") else None
                if lk in lora and not re.search(r"vision|multi_modal", k):
                    a, b, s = lora[lk]
                    t = (t.float() + s * (b.float() @ a.float())).to(t.dtype)
                    used.add(lk)
                out[k] = t.contiguous()
        save_file(out, str(dst / shard.name), metadata={**meta, "format": "pt"})
        del out
    missing = set(lora) - used
    if missing:
        fail(f"학습한 부분 {len(missing)}개를 기본 모델에서 찾지 못했습니다. 자세한 기록을 확인해 주세요.")
    print(f"학습한 층 {len(used)}개를 합쳤습니다.", flush=True)


def main(adapter_dir, out_dir, name):
    base = files()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "merged.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    merge(base, adapter_dir, tmp)

    conv = Path(os.environ.get("LLAMA_CPP") or "") / "convert_hf_to_gguf.py"
    if not conv.exists():
        fail("GGUF 변환 도구가 없습니다. 모델 받기에서 LLM 실행 도구를 다시 설치해 주세요.")
    gguf = out_dir / f"{name}.gguf"
    part = out_dir / f"{name}.gguf.part"
    emit(type="progress", pct=50, stage="GGUF로 바꾸는 중")
    p = subprocess.Popen([sys.executable, str(conv), str(tmp), "--outtype", "q8_0", "--outfile", str(part)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    n = 0
    for line in p.stdout:
        line = line.rstrip()
        if line:
            print(line, flush=True)
            n += 1
            if n % 20 == 0:
                emit(type="progress", pct=round(95 - 45 * 0.98 ** (n / 20), 1), stage="GGUF로 바꾸는 중")
    if p.wait() != 0 or not part.exists():
        fail("GGUF로 바꾸지 못했습니다. 자세한 기록을 확인해 주세요.")
    part.replace(gguf)
    shutil.rmtree(tmp, ignore_errors=True)

    system = os.environ.get("LLM_SYSTEM") or ""
    mf = out_dir / "Modelfile"
    mf.write_text(f"FROM ./{gguf.name}\n" + (f'SYSTEM """{system.replace(chr(34) * 3, "")}"""\n' if system else "")
                  + "PARAMETER temperature 0.7\n", encoding="utf-8")
    emit(type="result", data={"gguf": str(gguf), "modelfile": str(mf), "size_mb": round(gguf.stat().st_size / 1024 ** 2)})
    emit(type="progress", pct=100, stage="완료")


if __name__ == "__main__":
    main(*sys.argv[1:4])
