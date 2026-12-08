"""Documents in the LLM tab: reading .docx, .md and plain text, cutting them into chunks, turning what the base
model writes into question-answer pairs (with a stand-in for the model), and the data API around it."""
import importlib.util
import io
import json
import zipfile

import pytest
import requests

from conftest import start_server
from server import llm_data
from server.workers import llm_qa

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def docx(paras):
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r><w:r><w:tab/><w:t>끝</w:t></w:r></w:p>" for p in paras)
    xml = f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body>{body}<w:tbl><w:tr><w:tc><w:p><w:r><w:t>표 칸</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


RULES = "\n\n".join(f"제{i}조 휴가는 입사 첫해에 {i + 10}일이 주어지고, 신청은 사흘 전까지 팀장에게 해야 한다. 회사 대표번호는 010-1234-5678이다." * 3
                    for i in range(1, 9))


def test_documents_are_read_and_cut_into_chunks():
    t = llm_data.docx_text(docx(["첫 문단", "둘째 문단"]))
    assert t.splitlines() == ["첫 문단\t끝", "둘째 문단\t끝", "표 칸"]
    info = llm_data.inspect("규정.docx", docx([RULES[:900], RULES[900:1800]]))
    assert info["kind"] == "doc" and info["count"] >= 1 and info["chars"] > 1000
    parts = llm_data.chunks(RULES)
    assert len(parts) >= 2 and all(len(p) <= llm_data.CHUNK_CHARS for p in parts)
    assert "".join(parts).replace("\n", "").replace(" ", "") == RULES.replace("\n", "").replace(" ", "")   # nothing lost
    long = "가" * 5000                                  # no sentence end at all: cut anyway
    assert all(len(p) <= llm_data.CHUNK_CHARS * 1.2 for p in llm_data.chunks(long))
    # plain text that is not a KakaoTalk export is a document now, and markdown too
    assert llm_data.inspect("메모.txt", RULES.encode())["kind"] == "doc"
    assert llm_data.inspect("readme.md", ("# 제목\n\n" + RULES).encode("utf-8"))["kind"] == "doc"
    assert llm_data.inspect("빈.txt", "짧음".encode())["error"]
    assert llm_data.inspect("깨짐.docx", b"not a zip")["error"]


@pytest.mark.skipif(importlib.util.find_spec("pypdf") is not None, reason="pypdf is installed here")
def test_a_pdf_without_its_reader_asks_for_it():
    info = llm_data.inspect("a.pdf", b"%PDF-1.4")
    assert info["need_tool"] == "pypdf" and "설치" in info["error"]


def test_pairs_are_read_from_what_the_model_wrote():
    text = """Q: 입사 첫해 휴가는 며칠인가요?
A: 11일이에요.

**질문 2:** 휴가는 언제까지 신청하나요?
**답 2:** 사흘 전까지 팀장에게
신청해야 해요.
Q: 이 글에서 말하는 것은?
A: 휴가 규정이에요.
Q: 입사 첫해 휴가는 며칠인가요?
A: 중복이에요."""
    pairs = llm_qa.parse(text)
    assert pairs == [("입사 첫해 휴가는 며칠인가요?", "11일이에요."),
                     ("휴가는 언제까지 신청하나요?", "사흘 전까지 팀장에게\n신청해야 해요.")]
    assert llm_qa.parse("그냥 아무 말") == []
    assert llm_qa.how_many("가" * 100) == 1 and llm_qa.how_many("가" * 1200) == 3 and llm_qa.how_many("가" * 9000) == 5


def test_pairs_are_written_chunk_by_chunk_and_carry_on(tmp_path):
    (tmp_path / "a.docx.json").write_text(json.dumps({"chunks": ["첫째 조각 " * 120, "둘째 조각 " * 120, "셋째"]}))
    (tmp_path / "b.md.json").write_text(json.dumps({"chunks": ["다른 문서 " * 80]}))
    asked = []

    def ask(msgs, max_new):
        asked.append(msgs[0]["content"])
        if "셋째" in msgs[0]["content"] and len(asked) < 4:
            raise RuntimeError("stopped")             # one chunk fails: the rest still run
        return "Q: 무엇이 들어 있나요?\nA: 조각 내용이에요.\nQ: 또 무엇이 있나요?\nA: 다른 내용이에요."

    llm_qa.run(tmp_path, ask, "Qwen3-4B")
    a = json.loads((tmp_path / "a.docx.qa.json").read_text(encoding="utf-8"))
    assert a["done"] == [0, 1, 2] and a["model"] == "Qwen3-4B"
    assert [x["chunk"] for x in a["items"]] == [0, 0, 1, 1]          # the failed chunk wrote nothing
    assert "[글]\n첫째 조각" in asked[0] and "2개" in asked[0]
    n = len(asked)
    llm_qa.run(tmp_path, ask)                                          # everything done: nothing asked again
    assert len(asked) == n
    a["done"].remove(2)
    (tmp_path / "a.docx.qa.json").write_text(json.dumps(a))
    llm_qa.run(tmp_path, ask)                                          # carries on with the missing chunk only
    assert len(asked) == n + 1 and "셋째" in asked[-1]
    a = json.loads((tmp_path / "a.docx.qa.json").read_text(encoding="utf-8"))
    assert [x["chunk"] for x in a["items"]] == [0, 0, 1, 1, 2]


def test_documents_through_the_data_api(tmp_path):
    url, proc = start_server(tmp_path, STUDIO_HF_BASE="http://127.0.0.1:9", PIP_NO_INDEX="1")
    try:
        did = requests.post(f"{url}/api/llm/data", json={"name": "회사 규정"}).json()["id"]
        r = requests.post(f"{url}/api/llm/data/{did}/files", files=[
            ("files", ("규정.docx", docx([RULES[:1000], RULES[1000:2400]]))), ("files", ("안내.txt", RULES.encode()))]).json()
        assert all(x["ok"] for x in r["report"]) and {f["kind"] for f in r["dataset"]["files"]} == {"doc"}
        assert "chunks" not in r["dataset"]["files"][0]                       # kept beside the data, not in its list
        n = r["dataset"]["files"][1]["count"]
        d = tmp_path / "llm_data" / did
        assert len(json.loads((d / "docs" / "안내.txt.json").read_text(encoding="utf-8"))["chunks"]) == n
        assert r["dataset"]["count"] == 0                                     # nothing to learn before the pairs exist

        # the base model is not ready here: refused before anything starts
        bad = requests.post(f"{url}/api/llm/data/{did}/qa", json={"engine": "qwen3_4b"})
        assert bad.status_code == 400 and "준비" in bad.json()["detail"]
        assert requests.post(f"{url}/api/llm/data/{did}/qa", json={"engine": "xtts"}).status_code == 400

        # what the worker leaves behind becomes samples (masked), questions first
        (d / "docs" / "안내.txt.qa.json").write_text(json.dumps({"done": [0, 1], "items": [
            {"chunk": 0, "q": "휴가는 며칠인가요?", "a": "11일이에요."},
            {"chunk": 1, "q": "대표번호는요?", "a": "010-1234-5678이에요."}]}, ensure_ascii=False), encoding="utf-8")
        meta = requests.patch(f"{url}/api/llm/data/{did}", json={"mask": True}).json()
        f = next(x for x in meta["files"] if x["name"] == "안내.txt")
        assert f["qa_done"] == 2 and f["qa_count"] == 2 and meta["count"] == 2
        s = requests.get(f"{url}/api/llm/data/{did}/samples").json()
        assert s[0]["source"] == "doc" and s[0]["messages"][0] == {"role": "user", "content": "휴가는 며칠인가요?"}
        assert "5678" not in s[1]["messages"][1]["content"]
        listed = next(x for x in requests.get(f"{url}/api/llm/data").json() if x["id"] == did)
        assert "qa_job" in listed and listed["qa_job"] is None

        requests.delete(f"{url}/api/llm/data/{did}/files/안내.txt")
        assert not (d / "docs" / "안내.txt.json").exists() and not (d / "docs" / "안내.txt.qa.json").exists()
        bad = requests.post(f"{url}/api/llm/data/{did}/files", files=[("files", ("x.hwp", b"x"))]).json()
        assert not bad["report"][0]["ok"] and "pdf" in bad["report"][0]["message"]
    finally:
        proc.kill()
        proc.wait()
