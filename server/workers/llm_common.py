"""What the LLM workers share: loading a model from its downloaded folder, and turning a conversation into
tokens the same way for training, chatting and checking. Runs in the LLM environment (envs.SPECS["llm"]),
so it uses only the standard library and that environment's packages.
"""
import json
import os
import sys
from pathlib import Path

for _k, _v in {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "USE_HUB_KERNELS": "NO",
               "TOKENIZERS_PARALLELISM": "false", "TRANSFORMERS_VERBOSITY": "error"}.items():
    os.environ.setdefault(_k, _v)   # every file comes from the model's download, nothing from the internet

# LoRA learns beside these layers of the language part; a vision part (Gemma 3) is left alone
LORA_TARGET = r"^(?!.*(vision|multi_modal)).*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$"
DUMMY = "⁣STUDIO_END⁣"


def emit(**ev):
    print("@@" + json.dumps(ev, ensure_ascii=False), flush=True)


def fail(msg):
    emit(type="error", message=msg)
    sys.exit(1)


def files():
    d = Path(os.environ.get("LLM_FILES") or "")
    if not (d / "config.json").exists():
        fail("모델 파일이 없어요. 모델 다운로드에서 다시 받아 주세요.")
    return d


def family(d):
    cfg = json.loads((Path(d) / "config.json").read_text(encoding="utf-8"))
    return "gemma" if str(cfg.get("model_type", "")).startswith("gemma") else "qwen"


def template_kw(tok):
    # Qwen3 can "think" before answering; the studio teaches and asks for direct answers
    return {"enable_thinking": False} if "enable_thinking" in (tok.chat_template or "") else {}


def with_system(messages, system):
    return ([{"role": "system", "content": system}] if system else []) + list(messages)


def prompt_text(tok, messages, system):
    """The conversation so far, ending where the model starts its answer."""
    return tok.apply_chat_template(with_system(messages, system), tokenize=False, add_generation_prompt=True,
                                   **template_kw(tok))


def end_text(tok):
    """What the template writes after an answer (e.g. <|im_end|>), so the model learns to stop."""
    full = tok.apply_chat_template([{"role": "user", "content": "a"}, {"role": "assistant", "content": DUMMY}],
                                   tokenize=False, **template_kw(tok))
    return full[full.rindex(DUMMY) + len(DUMMY):]


def encode(tok, messages, system, max_len, end):
    """-> (input ids, labels) with only the last answer learned, or None when it cannot fit.
    Old turns are dropped first; the answer is cut only as a last resort."""
    msgs = list(messages)
    while True:
        p = tok(prompt_text(tok, msgs[:-1], system), add_special_tokens=False).input_ids
        a = tok(msgs[-1]["content"] + end, add_special_tokens=False).input_ids
        if len(p) + len(a) <= max_len or len(msgs) <= 2:
            break
        msgs = msgs[2:]   # still starts with the other side
    if len(p) >= max_len * 0.75:
        return None
    a = a[:max_len - len(p)]
    return p + a, [-100] * len(p) + a


def load(d, gpu, quantize=True):
    """Tokenizer and model. On the GPU the base sits in 4 bits (QLoRA), which is what lets an 8B model
    train on a 12GB card; on the CPU it stays in bfloat16."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    tok = AutoTokenizer.from_pretrained(str(d))
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    kw = {"dtype": torch.bfloat16, "low_cpu_mem_usage": True}
    if family(d) == "gemma":
        kw["attn_implementation"] = "eager"   # recommended for Gemma 3; other kernels can go unstable
    if gpu and quantize:
        bf16 = torch.cuda.is_bf16_supported()
        kw["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16 if bf16 else torch.float16)
        kw["device_map"] = {"": 0}
    try:
        model = AutoModelForCausalLM.from_pretrained(str(d), **kw)
    except ValueError:   # a model with a vision part that the causal-LM loader does not take
        from transformers import AutoModelForImageTextToText
        model = AutoModelForImageTextToText.from_pretrained(str(d), **kw)
    if not gpu:
        model.to("cpu")
    model.eval()
    return tok, model


def generate(tok, model, messages, system, max_new=200, temperature=0.7, top_p=0.9, streamer=None):
    import torch
    ids = tok(prompt_text(tok, messages, system), add_special_tokens=False, return_tensors="pt").input_ids
    ids = ids.to(next(model.parameters()).device)
    sample = temperature and temperature > 0.01
    with torch.inference_mode():
        out = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=max_new,
                             do_sample=bool(sample), temperature=temperature if sample else None,
                             top_p=top_p if sample else None, repetition_penalty=1.05,
                             pad_token_id=tok.pad_token_id, streamer=streamer)
    return tok.decode(out[0, ids.shape[1]:], skip_special_tokens=True).strip(), int(out.shape[1] - ids.shape[1])
