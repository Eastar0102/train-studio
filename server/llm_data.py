"""Text data for the LLM tab: turn what people already have into conversations to learn from.

  chat   KakaoTalk exports (PC .txt, Android, iPhone, and the CSV some versions save). The user says which
         speaker is them; every turn of theirs becomes an answer to learn, with the turns before it as context.
  table  Question/answer sheets (.csv, .tsv, .xlsx): one row, one exchange.
  jsonl  Files already made for fine-tuning: {"messages": [...]}, {"instruction", "input", "output"},
         {"prompt", "response"}, {"question", "answer"}.
  doc    Documents (.pdf, .docx, .md, and .txt that is not a chat). Their text is cut into chunks here; the
         base model then writes question-answer pairs from each chunk (workers/llm_qa.py), and those pairs,
         once the user has looked them over, are what the model learns.

Every sample is {"id", "messages": [{"role": "user"|"assistant", "content"}...], "source", "include"}; the
last message is the answer the model learns, the ones before it are what it sees first.
Personal numbers (phone, resident and card numbers, e-mail) are masked unless the user turns it off.
"""
import csv
import hashlib
import io
import json
import re
import zipfile
from xml.etree import ElementTree

TEXT_EXT = {".txt", ".csv", ".tsv", ".jsonl", ".json", ".xlsx", ".pdf", ".docx", ".md", ".markdown"}
CHUNK_CHARS = 1200       # one chunk of a document: about one page, a few hundred tokens
MAX_DOC_CHARS = 3_000_000
MAX_XML = 64 << 20       # a .docx part bigger than this is refused (zip bomb)
MAX_CONTEXT = 4          # turns of conversation shown before each answer
SESSION_GAP_MIN = 120    # a longer silence starts a new conversation

# ---------------------------------------------------------------- reading files
def read_text(raw: bytes):
    for enc in ("utf-8-sig", "cp949", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def xlsx_rows(raw: bytes):
    """The first sheet of an .xlsx as rows of strings (standard library only)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    z = zipfile.ZipFile(io.BytesIO(raw))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
    sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
    if not sheets:
        return []
    rows = []
    for r in ElementTree.fromstring(z.read(sheets[0])).iter(f"{{{ns['m']}}}row"):
        cells = {}
        for c in r.findall("m:c", ns):
            col = re.match(r"[A-Z]+", c.get("r", "A")).group()
            idx = 0
            for ch in col:
                idx = idx * 26 + ord(ch) - 64
            t, v = c.get("t"), c.find("m:v", ns)
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{{{ns['m']}}}t"))
            else:
                val = v.text if v is not None else ""
            cells[idx - 1] = val or ""
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def table_rows(name, raw):
    if name.lower().endswith(".xlsx"):
        return xlsx_rows(raw)
    text = read_text(raw)
    delim = "\t" if name.lower().endswith(".tsv") or text.split("\n", 1)[0].count("\t") > text.split("\n", 1)[0].count(",") else ","
    return [r for r in csv.reader(io.StringIO(text), delimiter=delim)]


# ---------------------------------------------------------------- KakaoTalk
_PC = re.compile(r"^\[(.+?)\] \[(오전|오후) (\d{1,2}):(\d{2})\] ?(.*)$")
_PC_DATE = re.compile(r"^-+ (\d{4})년 (\d{1,2})월 (\d{1,2})일 .*-+$")
_AND = re.compile(r"^(\d{4})년 (\d{1,2})월 (\d{1,2})일 (오전|오후) (\d{1,2}):(\d{2}), (.+?) : ?(.*)$")
_IOS = re.compile(r"^(\d{4})\. ?(\d{1,2})\. ?(\d{1,2})\.? (오전|오후) (\d{1,2}):(\d{2}), (.+?) : ?(.*)$")
_DATE_ONLY = re.compile(r"^(\d{4})(년 |\. ?)(\d{1,2})(월 |\. ?)(\d{1,2})(일|\.)?( \S+요일)?( (오전|오후) \d{1,2}:\d{2})?$")
_SYSTEM = re.compile(r"님이 (들어왔습니다|나갔습니다|.*초대했습니다)|님을 내보냈습니다|채팅방 관리자가|저장한 날짜|님과 카카오톡 대화$")
_PLACEHOLDER = re.compile(r"^(사진( \d+장)?|동영상|이모티콘|음성메시지|삭제된 메시지입니다\.?|메시지가 삭제되었습니다\.?|"
                          r"파일: .*|보이스톡.*|페이스톡.*|송금.*|지도: .*|샵검색: .*|\(이모티콘\)|https?://\S+)$")


def _minutes(y, mo, d, ampm, h, mi):
    h = int(h) % 12 + (12 if ampm == "오후" else 0)
    return ((int(y) * 12 + int(mo)) * 31 + int(d)) * 1440 + h * 60 + int(mi)


def is_kakao(text):
    head = text[:4000].splitlines()
    return sum(1 for l in head if _PC.match(l) or _AND.match(l) or _IOS.match(l)) >= 2 or (head and "카카오톡 대화" in head[0])


def parse_kakao(text):
    """-> (messages [(minute or None, speaker, text)], other person's name from the header or None)."""
    lines = text.replace("\r\n", "\n").split("\n")
    other = None
    m = re.match(r"^(.+?) 님과 카카오톡 대화", lines[0].strip()) if lines else None
    if m:
        other = m.group(1)
    out, day = [], None
    for line in lines:
        s = line.rstrip()
        if not s.strip():
            continue
        if (m := _PC_DATE.match(s.strip())):
            day = m.groups()
            continue
        if (m := _PC.match(s)):
            name, ampm, h, mi, body = m.groups()
            t = _minutes(*day, ampm, h, mi) if day else None
            out.append([t, name.strip(), body])
            continue
        m = _AND.match(s) or _IOS.match(s)
        if m:
            y, mo, d, ampm, h, mi, name, body = m.groups()
            out.append([_minutes(y, mo, d, ampm, h, mi), name.strip(), body])
            continue
        if _DATE_ONLY.match(s.strip()) or _SYSTEM.search(s):
            continue
        if out:   # a message that goes on over several lines
            out[-1][2] += "\n" + s
    return [tuple(x) for x in out], other


def kakao_csv(rows):
    """Some KakaoTalk versions save Date,User,Message rows."""
    out = []
    for r in rows[1:]:
        if len(r) >= 3 and r[1].strip():
            out.append((None, r[1].strip(), r[2]))
    return out


def speakers(msgs):
    count = {}
    for _, who, _ in msgs:
        count[who] = count.get(who, 0) + 1
    return sorted(count.items(), key=lambda kv: -kv[1])


def guess_me(msgs, other):
    """In a one-to-one export the header names the other person, so the remaining speaker is the user."""
    names = [n for n, _ in speakers(msgs)]
    if other and len(names) == 2 and other in names:
        return next(n for n in names if n != other)
    return None


def _clean(text):
    lines = [l for l in text.split("\n") if l.strip() and not _PLACEHOLDER.match(l.strip())]
    return "\n".join(lines).strip()


def chat_samples(msgs, me, context=MAX_CONTEXT, gap=SESSION_GAP_MIN):
    """Every turn of `me` that answers someone becomes one sample, with up to `context` turns before it."""
    group = len(speakers(msgs)) > 2
    turns = []   # [speaker, text, minute, session]
    session, last_t = 0, None
    for t, who, text in msgs:
        text = _clean(text)
        if t is not None and last_t is not None and t - last_t > gap:
            session += 1
        if t is not None:
            last_t = t
        if not text:
            continue
        if turns and turns[-1][0] == who and turns[-1][3] == session:
            turns[-1][1] += "\n" + text
        else:
            turns.append([who, text, t, session])
    out = []
    for i, (who, text, _, sess) in enumerate(turns):
        if who != me or i == 0 or turns[i - 1][0] == me or turns[i - 1][3] != sess:
            continue
        ctx = [x for x in turns[max(0, i - context):i] if x[3] == sess]
        while ctx and ctx[0][0] == me:          # a conversation the model sees starts with the other side
            ctx.pop(0)
        messages = []
        for w, tx, _, _ in ctx:
            role = "assistant" if w == me else "user"
            content = f"{w}: {tx}" if role == "user" and group else tx
            if messages and messages[-1]["role"] == role:   # several people in a row: one user turn
                messages[-1]["content"] += "\n" + content
            else:
                messages.append({"role": role, "content": content})
        messages.append({"role": "assistant", "content": text})
        out.append(messages)
    return out


# ---------------------------------------------------------------- tables and JSONL
_Q = ("질문", "question", "input", "prompt", "instruction", "지시", "user", "사용자", "q", "문의", "입력")
_A = ("답변", "answer", "output", "response", "completion", "assistant", "응답", "a", "답", "출력")


def table_samples(rows):
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    head = [c.strip().lower() for c in rows[0]]
    qi = next((i for i, h in enumerate(head) if h in _Q), None)
    ai = next((i for i, h in enumerate(head) if h in _A), None)
    header = qi is not None or ai is not None
    if qi is None or ai is None:     # no header we know: first column asks, second answers
        qi, ai = 0, 1
    body = rows[1:] if header else rows
    out = []
    for r in body:
        q = r[qi].strip() if qi < len(r) else ""
        a = r[ai].strip() if ai < len(r) else ""
        if q and a:
            out.append([{"role": "user", "content": q}, {"role": "assistant", "content": a}])
    return out


def json_samples(text):
    text = text.strip()
    if text.startswith("["):
        items = json.loads(text)
    else:
        items = [json.loads(l) for l in text.splitlines() if l.strip()]
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        if isinstance(it.get("messages") or it.get("conversations"), list):
            msgs = []
            for m in it.get("messages") or it.get("conversations"):
                role = m.get("role") or {"human": "user", "gpt": "assistant"}.get(m.get("from"), m.get("from"))
                content = m.get("content") if "content" in m else m.get("value")
                if role in ("user", "assistant") and isinstance(content, str) and content.strip():
                    msgs.append({"role": role, "content": content.strip()})
                elif role == "system" and isinstance(content, str):
                    pass   # the system message is set once for the whole model in step 3
            while msgs and msgs[-1]["role"] != "assistant":
                msgs.pop()
            if len(msgs) >= 2 and msgs[0]["role"] == "user":
                out.append(msgs)
            continue
        q = it.get("instruction") or it.get("prompt") or it.get("question") or it.get("input") or ""
        extra = it.get("input") if it.get("instruction") else ""
        a = it.get("output") or it.get("response") or it.get("completion") or it.get("answer") or ""
        q = (str(q).strip() + ("\n\n" + str(extra).strip() if extra else "")).strip()
        if q and str(a).strip():
            out.append([{"role": "user", "content": q}, {"role": "assistant", "content": str(a).strip()}])
    return out


# ---------------------------------------------------------------- privacy
_MASKS = [
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[이메일]"),
    (re.compile(r"(?<!\d)\d{6}-?[1-4]\d{6}(?!\d)"), "[주민번호]"),
    (re.compile(r"(?<!\d)\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{4}(?!\d)"), "[카드번호]"),
    (re.compile(r"(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"), "[전화번호]"),
    (re.compile(r"(?<!\d)0\d{1,2}[-. ]\d{3,4}[-. ]\d{4}(?!\d)"), "[전화번호]"),
]
_ACCOUNT = re.compile(r"(?<!\d)\d{2,6}-\d{2,6}-\d{2,8}(-\d{1,3})?(?!\d)")


def mask(text):
    for rx, tag in _MASKS:
        text = rx.sub(tag, text)
    # bank accounts look like dates (2024-01-01) unless they are long enough
    return _ACCOUNT.sub(lambda m: "[계좌번호]" if sum(c.isdigit() for c in m.group()) >= 10 else m.group(), text)


# ---------------------------------------------------------------- one file -> samples
# ---------------------------------------------------------------- documents
class MissingTool(Exception):
    """A document needs a reader that is not installed yet (PDF: pypdf)."""


def docx_text(raw: bytes):
    """The text of a Word .docx, paragraph by paragraph (standard library only)."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    if z.getinfo("word/document.xml").file_size > MAX_XML:
        raise ValueError("문서가 너무 큽니다")
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    out = []
    for p in ElementTree.fromstring(z.read("word/document.xml")).iter(w + "p"):
        parts = []
        for el in p.iter():
            if el.tag == w + "t":
                parts.append(el.text or "")
            elif el.tag == w + "tab":
                parts.append("\t")
            elif el.tag in (w + "br", w + "cr"):
                parts.append("\n")
        out.append("".join(parts))
    return "\n".join(out)


def pdf_text(raw: bytes):
    """-> (text, pages). Needs pypdf; a scanned PDF (pictures of pages) has no text to read."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise MissingTool("pypdf")
    r = PdfReader(io.BytesIO(raw))
    if r.is_encrypted and not r.decrypt(""):
        raise ValueError("암호가 걸린 PDF입니다. 암호를 푼 PDF를 넣어 주세요.")
    pages = [(pg.extract_text() or "") for pg in r.pages]
    return "\n\n".join(pages), len(pages)


def clean_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def doc_text(name, raw):
    """-> (text, pages or None) of a document."""
    low = name.lower()
    if low.endswith(".pdf"):
        text, pages = pdf_text(raw)
    elif low.endswith(".docx"):
        text, pages = docx_text(raw), None
    else:
        text, pages = read_text(raw), None
    return clean_text(text)[:MAX_DOC_CHARS], pages


def chunks(text, size=CHUNK_CHARS):
    """Cut a document into pieces of about `size` characters (at most 1.2 times that), at paragraph ends
    where it can, else at sentence ends. A very short last piece joins the one before."""
    pieces = []
    for para in re.split(r"\n\s*\n|\n(?=#)", text):
        para = para.strip()
        while len(para) > size:          # a long paragraph: cut at the last sentence end that fits
            cut = max(para.rfind(x, 0, size) for x in (". ", "다. ", "? ", "! ", "\n", "。"))
            cut = cut + 1 if cut > size // 3 else size
            pieces.append(para[:cut].strip())
            para = para[cut:].strip()
        if para:
            pieces.append(para)
    out = []
    for p in pieces:
        if out and len(out[-1]) + len(p) + 2 <= size:
            out[-1] += "\n\n" + p
        else:
            out.append(p)
    if len(out) > 1 and len(out[-1]) < size // 5 and len(out[-2]) + len(out[-1]) <= size * 1.2:
        out[-2] += "\n\n" + out.pop()
    return [c for c in out if len(c) >= 20]


def doc_samples(items, name, masking=True):
    """Question-answer pairs the base model wrote from a document (workers/llm_qa.py) as samples."""
    res = []
    for it in items:
        q, a = it["q"], it["a"]
        if masking:
            q, a = mask(q), mask(a)
        msgs = [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
        key = hashlib.sha1(json.dumps([name, it.get("chunk"), msgs], ensure_ascii=False).encode()).hexdigest()[:12]
        res.append({"id": key, "file": name, "source": "doc", "chunk": it.get("chunk"), "messages": msgs, "include": True})
    return res


def inspect(name, raw):
    """What a file is and what it holds. -> {"kind", "count", "speakers", "me", "error"}"""
    low = name.lower()
    try:
        if low.endswith((".pdf", ".docx", ".md", ".markdown")):
            return inspect_doc(name, raw)
        if low.endswith((".jsonl", ".json")):
            return {"kind": "jsonl", "count": len(json_samples(read_text(raw)))}
        if low.endswith((".csv", ".tsv", ".xlsx")):
            rows = table_rows(name, raw)
            if rows and [c.strip().lower() for c in rows[0][:3]] == ["date", "user", "message"]:
                msgs = kakao_csv(rows)
                return {"kind": "chat", "count": len(msgs), "speakers": speakers(msgs), "me": None}
            return {"kind": "table", "count": len(table_samples(rows))}
        text = read_text(raw)
        if is_kakao(text):
            msgs, other = parse_kakao(text)
            return {"kind": "chat", "count": len(msgs), "speakers": speakers(msgs), "me": guess_me(msgs, other)}
        return inspect_doc(name, raw)    # any other text: a document
    except MissingTool:
        return {"kind": "doc", "count": 0, "need_tool": "pypdf",
                "error": "PDF를 읽는 도구(pypdf)가 아직 없습니다. ‘PDF 읽기 도구 설치’를 누른 뒤 다시 넣어 주세요."}
    except Exception as e:   # broken file: say so instead of failing the whole upload
        return {"kind": "unknown", "count": 0, "error": f"파일을 읽지 못했습니다: {e}"[:200]}


def inspect_doc(name, raw):
    text, pages = doc_text(name, raw)
    parts = chunks(text)
    if not parts:
        why = "글자를 찾지 못했습니다." + (" 스캔한 PDF(그림으로 된 쪽)는 읽을 수 없습니다." if pages else "")
        return {"kind": "doc", "count": 0, "error": why}
    if pages and len(text) < 30 * pages:
        return {"kind": "doc", "count": 0, "error": f"{pages}쪽인데 글자가 거의 없습니다. 스캔한 PDF는 읽을 수 없습니다."}
    return {"kind": "doc", "count": len(parts), "chars": len(text), "pages": pages, "chunks": parts}


def samples(name, raw, info, masking=True):
    kind = info.get("kind")
    if kind == "chat":
        if not info.get("me"):
            return []
        if name.lower().endswith((".csv", ".xlsx")):
            msgs = kakao_csv(table_rows(name, raw))
        else:
            msgs = parse_kakao(read_text(raw))[0]
        out = chat_samples(msgs, info["me"])
    elif kind == "table":
        out = table_samples(table_rows(name, raw))
    elif kind == "jsonl":
        out = json_samples(read_text(raw))
    else:
        return []
    res = []
    for msgs in out:
        if masking:
            msgs = [{**m, "content": mask(m["content"])} for m in msgs]
        key = hashlib.sha1(json.dumps([name, msgs], ensure_ascii=False).encode()).hexdigest()[:12]
        res.append({"id": key, "file": name, "source": kind, "messages": msgs, "include": True})
    return res
