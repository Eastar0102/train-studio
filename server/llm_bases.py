"""Base models the user adds to the LLM tab: a model folder on this PC, or a Hugging Face repository.

Both go through the same check before they are listed. It reads only small text files (config.json,
tokenizer_config.json) and file names and sizes: no weights are opened and no code that ships with a
model is run. What passes is kept in engines/custom_llm.json and becomes one more LLM to pick, trained,
chatted with and exported the same way as the built-in ones.

A folder is used where it is (nothing is copied). A repository is pinned to the commit it had when it
was checked, and its files are downloaded like the built-in models' (model_files, hf_download).
"""
import hashlib
import json
import os
import re
import time
from pathlib import Path

import requests

from . import model_files
from .store import read_json, write_json

REGISTRY = model_files.CUSTOM_LLM

# Architectures the LLM environment trains, chats with and exports to GGUF: their attention and MLP layers
# carry the names LoRA attaches to (workers/llm_common.LORA_TARGET), transformers has them built in, and
# llama.cpp's converter knows them.
SUPPORTED = {"llama": "Llama", "mistral": "Mistral", "qwen2": "Qwen2", "qwen3": "Qwen3", "gemma": "Gemma",
             "gemma2": "Gemma 2", "gemma3": "Gemma 3", "gemma3_text": "Gemma 3", "exaone4": "EXAONE 4.0"}
SUPPORTED_TEXT = "Llama, Mistral, Qwen2·Qwen3, Gemma 1·2·3, EXAONE 4.0 계열"
BYTES = {"bfloat16": 2, "float16": 2, "float32": 4}
OPEN_LICENSES = {"apache-2.0", "mit", "bsd-3-clause", "llama3", "llama3.1", "llama3.2", "llama3.3", "gemma"}


def hub():
    return os.environ.get("STUDIO_HF_BASE", "https://huggingface.co").rstrip("/")


def vram_for(params_b):
    """Rough GPU memory for QLoRA training: the base in 4 bits, the LoRA part and its optimizer, and room
    for one conversation. Close to the built-in models' figures (4B → 8GB, 8B → 11GB)."""
    return round(4 + 0.85 * params_b)


def check(cfg, names, weight_bytes, tok_cfg=None):
    """Can the studio train this model? cfg: config.json (None when missing), names: the files at the top of
    the folder or repository, weight_bytes: sizes of its .safetensors files, tok_cfg: tokenizer_config.json.
    -> {"ok", "problems": [...], "arch", "model_type", "params_b", "vram_gb"}"""
    problems = []
    low = [n.lower() for n in names]
    has_st = any(n.endswith(".safetensors") for n in low)
    out = {"ok": False, "problems": problems, "arch": "", "model_type": "", "params_b": 0, "vram_gb": 0}
    if cfg is None:
        if any(n.endswith(".gguf") for n in low):
            problems.append("GGUF 파일은 이미 줄여 둔 실행용 파일이라 학습할 수 없습니다. 같은 모델의 원본(safetensors) 파일을 넣어 주세요.")
        else:
            problems.append("Hugging Face 형식 모델이 아닙니다 (config.json이 없습니다).")
        return out
    mt = str(cfg.get("model_type") or "")
    out["model_type"], out["arch"] = mt, SUPPORTED.get(mt, mt or "알 수 없음")
    if cfg.get("auto_map"):
        problems.append("이 모델은 함께 들어 있는 별도 코드가 있어야 열립니다. 그런 코드는 안전을 위해 실행하지 않습니다.")
    elif mt not in SUPPORTED:
        problems.append(f"‘{mt or '알 수 없음'}’ 구조는 아직 학습할 수 없습니다. 지금 되는 구조: {SUPPORTED_TEXT}.")
    if cfg.get("quantization_config") or (cfg.get("text_config") or {}).get("quantization_config"):
        problems.append("이미 줄여 둔(양자화) 모델입니다. 줄이기 전 원본을 넣어 주세요.")
    if not has_st:
        if any(n.endswith((".bin", ".pt", ".pth")) for n in low):
            problems.append("가중치가 .bin 형식만 있습니다. 안전한 safetensors 형식이 들어 있는 모델을 골라 주세요.")
        elif any(n.endswith(".gguf") for n in low):
            problems.append("GGUF 파일만 있습니다. 학습하려면 원본(safetensors) 파일이 필요합니다.")
        else:
            problems.append("가중치 파일(.safetensors)이 없습니다.")
    if not {"tokenizer.json", "tokenizer.model", "vocab.json"} & set(low):
        problems.append("글자를 숫자로 바꾸는 토크나이저 파일이 없습니다 (tokenizer.json 등).")
    if not ((tok_cfg or {}).get("chat_template") or {"chat_template.jinja", "chat_template.json"} & set(low)):
        problems.append("대화 형식(chat template)이 없는 기본(base) 모델입니다. 이름에 Instruct, -it, Chat이 붙은 대화용 모델을 골라 주세요.")
    dtype = str(cfg.get("torch_dtype") or cfg.get("dtype") or (cfg.get("text_config") or {}).get("torch_dtype") or "bfloat16")
    params_b = sum(weight_bytes) / BYTES.get(dtype, 2) / 1e9
    out["params_b"], out["vram_gb"] = round(params_b, 2), vram_for(params_b)
    out["ok"] = not problems
    return out


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def find_folder(raw):
    """The model folder the user meant: the folder itself, or the one model folder inside it (for example a
    Hugging Face cache folder, models--Org--Name/snapshots/<commit>)."""
    d = Path(str(raw).strip().strip('"').strip("'")).expanduser()
    if not str(raw).strip() or not d.is_dir():
        raise ValueError("폴더를 찾지 못했습니다. 탐색기 주소창의 경로를 그대로 붙여 넣어 주세요.")
    if (d / "config.json").is_file():
        return d
    inside = [p.parent for p in list(d.glob("*/config.json")) + list(d.glob("*/*/config.json"))
              if any(p.parent.glob("*.safetensors"))]
    return inside[0] if len(inside) == 1 else d


def inspect_folder(raw):
    d = find_folder(raw)
    files = [p for p in d.iterdir() if p.is_file()]
    res = check(_read(d / "config.json"), [p.name for p in files],
                [p.stat().st_size for p in files if p.suffix.lower() == ".safetensors"], _read(d / "tokenizer_config.json"))
    size = sum(p.stat().st_size for p in files)
    lic = next((p.name for p in files if p.name.upper().startswith(("LICENSE", "LICENCE"))), "")
    return {**res, "source": "folder", "path": str(d.resolve()), "name": d.name if d.name not in ("", ".") else "내 모델",
            "gb": round(size / 2 ** 30, 2), "license": f"폴더의 {lic} 파일을 확인해 주세요" if lic else "모델을 받은 곳에서 확인해 주세요",
            "commercial": None}


def parse_repo(text):
    t = str(text or "").strip()
    m = re.match(r"^(?:(?:https?://)?(?:www\.)?(?:huggingface\.co|hf\.co)/)?([A-Za-z0-9][\w.-]*/[\w.-]+?)(?:\.git)?/?(?:[/?#].*)?$", t)
    if not m or m.group(1).split("/")[0] in ("datasets", "spaces"):
        raise ValueError("‘만든 곳/모델 이름’ 형식으로 적어 주세요. 예: Qwen/Qwen3-4B")
    return m.group(1)


def _get(url, what):
    try:
        r = requests.get(url, timeout=20)
    except requests.RequestException:
        raise ValueError("Hugging Face에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.")
    if r.status_code in (401, 403, 404):
        return None
    if r.status_code >= 400:
        raise ValueError(f"Hugging Face가 {what}을(를) 주지 않았습니다 ({r.status_code}). 잠시 뒤 다시 해 주세요.")
    try:
        return r.json()
    except ValueError:
        return None


def inspect_repo(text):
    repo = parse_repo(text)
    info = _get(f"{hub()}/api/models/{repo}", "모델 정보")
    if not info or not info.get("sha"):
        raise ValueError(f"Hugging Face에서 ‘{repo}’를 찾지 못했습니다. 이름을 확인해 주세요. 비공개 모델은 직접 받은 뒤 ‘내 PC의 폴더’로 추가해 주세요.")
    repo, sha = info.get("id") or info.get("modelId") or repo, info["sha"]
    card = info.get("cardData") or {}
    lic = card.get("license") or next((t[8:] for t in info.get("tags") or [] if t.startswith("license:")), "")
    base = {"source": "hub", "repo": repo, "revision": sha, "name": repo.split("/")[-1],
            "license": lic or "모델 카드에서 확인해 주세요", "commercial": (lic in OPEN_LICENSES) if lic else None,
            "url": f"https://huggingface.co/{repo}"}
    if info.get("gated"):
        return {**base, "ok": False, "arch": "", "model_type": "", "params_b": 0, "vram_gb": 0, "gb": 0,
                "problems": ["이 모델은 Hugging Face에 로그인해서 약관에 동의해야 받을 수 있습니다. 웹사이트에서 직접 받은 뒤 ‘내 PC의 폴더’로 추가해 주세요."]}
    tree = _get(f"{hub()}/api/models/{repo}/tree/{sha}?recursive=true", "파일 목록") or []
    top = [f for f in tree if f.get("type") == "file" and "/" not in f["path"]]
    names = [f["path"] for f in top]
    spec = {"include": model_files.LLM_INCLUDE, "exclude": model_files.LLM_EXCLUDE}
    take = [f for f in top if model_files.wanted(f["path"], spec)]
    raw = f"{hub()}/{repo}/resolve/{sha}"
    res = check(_get(f"{raw}/config.json", "config.json") if "config.json" in names else None, names,
                [f["size"] for f in take if f["path"].endswith(".safetensors")],
                _get(f"{raw}/tokenizer_config.json", "tokenizer_config.json") if "tokenizer_config.json" in names else None)
    return {**base, **res, "gb": round(sum(f["size"] for f in take) / 2 ** 30, 2)}


# ------------------------------------------------------------------ the list of added models
def entries():
    return read_json(REGISTRY, []) or []


def find(eid):
    return next((e for e in entries() if e["id"] == eid), None)


def add(res, name=""):
    """Keep a checked model. -> its entry."""
    if not res.get("ok"):
        raise ValueError(" ".join(res.get("problems") or ["이 모델은 추가할 수 없습니다."]))
    key = res["path"] if res["source"] == "folder" else f"{res['repo']}@{res['revision']}"
    have = entries()
    for e in have:
        if (e.get("path") if e["source"] == "folder" else f"{e['repo']}@{e['revision']}") == key:
            raise ValueError(f"이미 ‘{e['name']}’(으)로 추가해 둔 모델입니다.")
    e = {"id": "my_" + hashlib.sha1(key.lower().encode()).hexdigest()[:8], "name": (name or res["name"]).strip()[:60] or res["name"],
         **{k: res.get(k) for k in ("source", "path", "repo", "revision", "url", "arch", "model_type", "params_b",
                                    "vram_gb", "gb", "license", "commercial")}, "added": time.time()}
    write_json(REGISTRY, have + [e])
    model_files.load_custom()
    return e


def remove(eid):
    write_json(REGISTRY, [e for e in entries() if e["id"] != eid])
    model_files.CATALOG.pop(eid, None)
