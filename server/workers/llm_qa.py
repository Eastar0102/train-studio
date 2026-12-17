"""Worker: the base model reads each chunk of the user's documents and writes question-answer pairs that the
chunk answers. Those pairs, once the user has looked them over, are what the model is trained on, so it
learns to answer questions about the documents (not just to continue their sentences).

python -m server.workers.llm_qa <docs folder>
env LLM_FILES (the base model's folder)

For every <name>.json ({"chunks": [...]}) in the folder it writes <name>.qa.json:
{"items": [{"chunk", "q", "a"}], "done": [chunk numbers], "model": <folder>}. The file is saved after each
chunk, so a stopped job carries on where it stopped.
"""
import json
import re
import sys
from pathlib import Path

from server.workers.llm_common import emit, fail, files

SYSTEM = "너는 문서를 읽고 학습용 질문과 답을 만드는 도우미야."
PROMPT = """아래 글을 읽고, 이 글의 내용만으로 답할 수 있는 질문과 답을 {n}개 만들어 줘.
- 질문은 이 글을 읽지 않은 사람이 실제로 물어볼 법하게, 글 밖에서도 뜻이 통하게 써. ‘이 글에서’, ‘위 내용’ 같은 말은 쓰지 마.
- 답은 글에 있는 사실만으로, 한두 문장에서 몇 문장까지 완결되게 써. 글에 없는 내용은 지어내지 마.
- 글과 같은 언어로 써.
- 아래 형식만 지켜서 써:
Q: (질문)
A: (답)

[글]
{text}"""

PAIR = re.compile(r"(?:^|\n)\s*(?:\*\*)?\s*(?:Q|질문)\s*\d*\s*[:：.)]\s*(?:\*\*)?\s*(.+?)\s*\n\s*(?:\*\*)?\s*(?:A|답변|답)\s*\d*\s*[:：.)]\s*(?:\*\*)?\s*(.+?)"
                  r"(?=\n\s*(?:\*\*)?\s*(?:Q|질문)\s*\d*\s*[:：.)]|\Z)", re.S)
VAGUE = ("이 글", "위 글", "위 내용", "이 문서", "본문에서", "the text", "the passage")


def how_many(chunk):
    """More pairs from a longer chunk: about one for every 350 characters, 1 to 5."""
    return max(1, min(5, round(len(chunk) / 350)))


def parse(text):
    """The Q:/A: pairs in what the model wrote, cleaned; pairs that lean on ‘the text above’ are dropped."""
    out, seen = [], set()
    for q, a in PAIR.findall(text.strip()):
        q = re.sub(r"\s+", " ", q.strip(" *")).strip()
        a = a.strip().strip("*").strip()
        if not (4 <= len(q) <= 300 and 2 <= len(a) <= 1500) or any(v in q for v in VAGUE):
            continue
        if q.lower() in seen:
            continue
        seen.add(q.lower())
        out.append((q, a))
    return out


def run(folder, ask, model_name=""):
    """Write pairs for every chunk not done yet. ask(messages, max_new) -> the model's text."""
    docs = sorted(p for p in Path(folder).glob("*.json") if not p.name.endswith(".qa.json"))
    plan = []
    for p in docs:
        chunks = json.loads(p.read_text(encoding="utf-8"))["chunks"]
        out_p = p.with_name(p.name[:-5] + ".qa.json")
        state = json.loads(out_p.read_text(encoding="utf-8")) if out_p.exists() else {"items": [], "done": []}
        state["model"] = model_name or state.get("model", "")
        plan.append((p, chunks, out_p, state))
    total = sum(len(c) for _, c, _, _ in plan)
    done = sum(len(s["done"]) for _, _, _, s in plan)
    if not total:
        fail("문답을 만들 문서가 없습니다.")
    made = 0
    for p, chunks, out_p, state in plan:
        name = p.name[:-5]
        for i, chunk in enumerate(chunks):
            if i in state["done"]:
                continue
            n = how_many(chunk)
            try:
                text = ask([{"role": "user", "content": PROMPT.format(n=n, text=chunk)}], 160 * n + 80)
            except Exception as e:   # one chunk the model trips over should not cost the rest
                print(f"{name} {i + 1}번째 조각에서 멈췄습니다: {e}", flush=True)
                text = ""
            pairs = parse(text)[:n]
            state["items"] = [x for x in state["items"] if x["chunk"] != i] + [{"chunk": i, "q": q, "a": a} for q, a in pairs]
            state["done"].append(i)
            out_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
            done += 1
            made += len(pairs)
            emit(type="progress", pct=round(2 + 97 * done / total, 1), stage=f"{name} · {i + 1}/{len(chunks)}번째 조각 · 문답 {made}개")
            print(f"{name} {i + 1}/{len(chunks)}: 문답 {len(pairs)}개", flush=True)
    emit(type="result", data={"pairs": sum(len(s["items"]) for _, _, _, s in plan), "chunks": total})
    emit(type="progress", pct=100, stage="완료")


def main(folder):
    import torch
    from server.workers.llm_common import generate, load
    d = files()
    gpu = torch.cuda.is_available()
    emit(type="progress", pct=1, stage="모델 불러오는 중")
    tok, model = load(d, gpu=gpu)
    print(f"{d.name} · {'GPU' if gpu else 'CPU (느림)'}", flush=True)
    run(folder, lambda msgs, max_new: generate(tok, model, msgs, SYSTEM, max_new=max_new, temperature=0.3)[0], d.name)


if __name__ == "__main__":
    main(sys.argv[1])
