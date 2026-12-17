"""Model files of the connected models (TTS and LLM): where they come from, how big they are, their
license, and what is on disk. Downloading never runs code from them.

Each download is pinned to one revision of its Hugging Face repository, so the files (and their
sizes and checksums) are the ones listed here and do not change under the user.
"""
import fnmatch
import shutil
from pathlib import Path

from . import config
from .store import read_json

# what an LLM download takes: the config, the full-precision weights, the tokenizer and the chat template
LLM_INCLUDE = ["*.json", "*.safetensors", "merges.txt", "vocab.json", "tokenizer.model", "chat_template.jinja", "LICENSE"]
LLM_EXCLUDE = ["*/*"]        # models the user adds: only the top folder (not onnx/, original/ and the like)
CUSTOM_LLM = config.HOME / "engines" / "custom_llm.json"   # models added by the user (server/llm_bases.py)

CATALOG = {
    "f5_tts": {
        "name": "F5-TTS v1 Base", "repo": "SWivid/F5-TTS", "revision": "84e5a410d9cead4de2f847e7c9369a6440bdfaca",
        "include": ["F5TTS_v1_Base/*", "README.md"], "exclude": [],
        "gb": 1.31, "license": "CC-BY-NC-4.0 (가중치)", "commercial": False,
        "about": "공식 기본 모델 하나(F5TTS_v1_Base)와 소리를 만드는 vocos(MIT)를 받습니다. 같은 저장소의 예전 버전들은 받지 않습니다.",
        # the vocoder the model speaks through; the library would otherwise fetch it at run time
        "extra": [{"repo": "charactr/vocos-mel-24khz", "revision": "0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21",
                   "include": ["config.yaml", "pytorch_model.bin"], "exclude": [], "sub": "vocos"}],
    },
    "cosyvoice2": {
        "name": "CosyVoice 2 (0.5B)", "repo": "FunAudioLLM/CosyVoice2-0.5B", "revision": "eec1ae6c79877dbd9379285cf8789c9e0879293d",
        "include": ["*"], "exclude": ["asset/*", "*.batch.onnx", "*.fp32.onnx"],
        "gb": 3.79, "license": "Apache-2.0", "commercial": True,
        "about": "말하기에 필요한 파일만 받습니다. TensorRT용 파일과 예시 그림은 받지 않습니다.",
    },
    "xtts": {
        "name": "XTTS v2", "repo": "coqui/XTTS-v2", "revision": "6c2b0d75eae4b7047358e3b6bd9325f857d43f77",
        "include": ["*"], "exclude": ["samples/*"],
        "gb": 1.95, "license": "CPML (Coqui Public Model License, 비상업)", "commercial": False,
        "about": "예시 녹음(samples)은 받지 않습니다.",
    },
    # LLMs: the full-precision weights, so a trained model can also be merged and exported for Ollama
    "qwen3_1_7b": {
        "name": "Qwen3 1.7B", "repo": "Qwen/Qwen3-1.7B", "revision": "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e",
        "include": LLM_INCLUDE, "exclude": [],
        "gb": 3.8, "license": "Apache-2.0", "commercial": True,
        "about": "Alibaba Qwen의 공식 가중치입니다. 설명서(README)는 받지 않습니다.",
    },
    "qwen3_4b": {
        "name": "Qwen3 4B", "repo": "Qwen/Qwen3-4B", "revision": "1cfa9a7208912126459214e8b04321603b3df60c",
        "include": LLM_INCLUDE, "exclude": [],
        "gb": 7.51, "license": "Apache-2.0", "commercial": True,
        "about": "Alibaba Qwen의 공식 가중치입니다. 설명서(README)는 받지 않습니다.",
    },
    "qwen3_8b": {
        "name": "Qwen3 8B", "repo": "Qwen/Qwen3-8B", "revision": "b968826d9c46dd6066d109eabc6255188de91218",
        "include": LLM_INCLUDE, "exclude": [],
        "gb": 15.27, "license": "Apache-2.0", "commercial": True,
        "about": "Alibaba Qwen의 공식 가중치입니다. 설명서(README)는 받지 않습니다.",
    },
    # Google's own repositories ask each person to accept the terms while signed in; unsloth's copies are
    # the same weights without that step. The Gemma terms still apply and are shown before downloading.
    "gemma3_4b": {
        "name": "Gemma 3 4B", "repo": "unsloth/gemma-3-4b-it", "revision": "bf46152c47f5dd20b896357cb51abc4c03b8ee8c",
        "include": LLM_INCLUDE, "exclude": [],
        "gb": 8.05, "license": "Gemma 이용 약관 (ai.google.dev/gemma/terms)", "commercial": True,
        "about": "Google Gemma 3의 공식 가중치를 그대로 옮긴 unsloth 저장소에서 받습니다. 받으면 Gemma 이용 약관과 금지된 사용 정책을 따르기로 하는 것입니다.",
    },
    "gemma3_12b": {
        "name": "Gemma 3 12B", "repo": "unsloth/gemma-3-12b-it", "revision": "9478e665381f42974aa06177b019352fb6291876",
        "include": LLM_INCLUDE, "exclude": [],
        "gb": 22.74, "license": "Gemma 이용 약관 (ai.google.dev/gemma/terms)", "commercial": True,
        "about": "Google Gemma 3의 공식 가중치를 그대로 옮긴 unsloth 저장소에서 받습니다. 받으면 Gemma 이용 약관과 금지된 사용 정책을 따르기로 하는 것입니다.",
    },
}


def load_custom():
    """Repositories the user added in the LLM tab download like the models above (the download worker
    runs in its own process, so it reads them here too)."""
    for e in read_json(CUSTOM_LLM, []) or []:
        if e.get("source") == "hub":
            CATALOG[e["id"]] = {
                "name": e["name"], "repo": e["repo"], "revision": e["revision"], "include": LLM_INCLUDE,
                "exclude": LLM_EXCLUDE, "gb": e["gb"], "license": e["license"], "commercial": e.get("commercial"),
                "about": "직접 추가한 모델입니다. 확인할 때의 버전으로 고정해서 받습니다.", "custom": True}


load_custom()


def parts(eid):
    """Every repository one engine's download takes files from: the main one, then any extra ones,
    each into its own subfolder ("" = the top)."""
    spec = CATALOG[eid]
    main = {k: spec[k] for k in ("repo", "revision", "include", "exclude")}
    return [{**main, "sub": ""}] + list(spec.get("extra") or [])


def folder(eid):
    return config.HOME / "engines" / "weights" / eid


def wanted(path, spec):
    """True when a repository file belongs to the download."""
    if not any(fnmatch.fnmatch(path, p) for p in spec["include"]):
        return False
    return not any(fnmatch.fnmatch(path, p) for p in spec["exclude"])


def state(eid):
    """What is on disk: none, partial (stopped or broken download) or ready (every file, right sizes)."""
    d = folder(eid)
    if not d.exists() or not any(d.iterdir()):
        return "none", []
    man = read_json(d / "manifest.json")
    if not man:
        return "partial", []
    files = man.get("files") or []
    ok = all((d / f["path"]).is_file() and (d / f["path"]).stat().st_size == f["size"] for f in files)
    return ("ready" if ok else "partial"), files


def disk_mb(eid):
    d = folder(eid)
    if not d.exists():
        return 0
    return round(sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1024 ** 2)


def remove(eid):
    d = folder(eid)
    freed = disk_mb(eid)
    shutil.rmtree(d, ignore_errors=True)
    return freed


def public(eid):
    spec = CATALOG[eid]
    st, files = state(eid)
    return {"id": eid, **{k: spec[k] for k in ("name", "repo", "revision", "gb", "license", "commercial", "about")},
            "url": f"https://huggingface.co/{spec['repo']}", "folder": str(folder(eid)),
            "state": st, "files": files, "size_mb": disk_mb(eid)}
