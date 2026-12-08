"""The LLM tab: turning chats and sheets into conversations, the data API, chatting through the kept-alive
process (a stand-in worker), folding LoRA into the base weights for GGUF, and the training plan."""
import io
import json
import sys
import zipfile

import pytest

from server import config, envs, llm_data
from server.engines import ENGINES, LLM

PC = """홍길동 님과 카카오톡 대화
저장한 날짜 : 2024-03-02 10:00:00

--------------- 2024년 3월 1일 금요일 ---------------
[홍길동] [오후 3:21] 내일 회의 몇 시야?
[김민지] [오후 3:22] 10시야
[김민지] [오후 3:22] 자료는 내가 준비할게
[홍길동] [오후 3:23] 사진
[홍길동] [오후 3:23] 고마워
이거 두 줄째
[김민지] [오후 3:24] 응응 내 번호 010-1234-5678로 연락줘
--------------- 2024년 3월 2일 토요일 ---------------
[김민지] [오전 9:00] 좋은 아침
[홍길동] [오전 9:05] 굿모닝
"""

ANDROID = """2024년 3월 1일 오후 3:21
2024년 3월 1일 오후 3:21, 홍길동 : 점심 뭐 먹을까
2024년 3월 1일 오후 3:22, 김민지 : 김치찌개 어때
2024년 3월 1일 오후 3:23, 홍길동 : 좋아
"""

IOS = """2024. 3. 1. 오후 3:21, 홍길동 : 점심 뭐 먹을까
2024. 3. 1. 오후 3:22, 김민지 : 김치찌개 어때
"""


def test_kakao_formats_and_who_is_me():
    msgs, other = llm_data.parse_kakao(PC)
    assert other == "홍길동" and llm_data.guess_me(msgs, other) == "김민지"
    assert msgs[4][2] == "고마워\n이거 두 줄째"        # a message over two lines stays one
    assert dict(llm_data.speakers(msgs)) == {"홍길동": 4, "김민지": 4}
    for text in (ANDROID, IOS):
        assert llm_data.is_kakao(text)
        m, _ = llm_data.parse_kakao(text)
        assert [x[1] for x in m][:2] == ["홍길동", "김민지"]
    assert not llm_data.is_kakao("그냥 메모\n두 번째 줄")


def test_chat_turns_become_answers_to_learn():
    msgs, _ = llm_data.parse_kakao(PC)
    out = llm_data.chat_samples(msgs, "김민지")
    # my two messages in a row are one answer; photos are dropped; the next day is a new conversation
    assert out[0] == [{"role": "user", "content": "내일 회의 몇 시야?"},
                      {"role": "assistant", "content": "10시야\n자료는 내가 준비할게"}]
    assert out[1][-2] == {"role": "user", "content": "고마워\n이거 두 줄째"}
    assert out[1][0]["role"] == "user" and out[1][-1]["content"].startswith("응응")
    assert len(out) == 2   # 좋은 아침 opens the next day, nobody to answer
    for s in out:          # roles always alternate, as chat templates require
        assert all(a["role"] != b["role"] for a, b in zip(s, s[1:]))


def test_group_chat_names_the_speakers():
    msgs = [(0, "A", "안녕"), (1, "B", "반가워"), (2, "나", "다들 안녕")]
    out = llm_data.chat_samples(msgs, "나")
    assert out == [[{"role": "user", "content": "A: 안녕\nB: 반가워"}, {"role": "assistant", "content": "다들 안녕"}]]


def xlsx(rows):
    """A minimal .xlsx with inline strings."""
    cells = "".join(
        "<row>" + "".join(f'<c r="{chr(65 + j)}{i + 1}" t="inlineStr"><is><t>{v}</t></is></c>' for j, v in enumerate(r)) + "</row>"
        for i, r in enumerate(rows))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   f"<sheetData>{cells}</sheetData></worksheet>")
    return b.getvalue()


def test_tables_and_jsonl():
    csv = "번호,질문,답변\n1,환불은 어떻게 해요?,주문 내역에서 환불 신청을 눌러 주세요.\n2,,빈 질문\n".encode("utf-8")
    info = llm_data.inspect("faq.csv", csv)
    assert info == {"kind": "table", "count": 1}
    assert llm_data.samples("faq.csv", csv, info)[0]["messages"][1]["content"].startswith("주문 내역")
    assert llm_data.table_samples([["안녕", "반가워요"], ["뭐해", "일해요"]])[1][0]["content"] == "뭐해"   # no header
    x = xlsx([["question", "answer"], ["배송 기간은?", "2~3일 걸려요."]])
    assert llm_data.inspect("faq.xlsx", x)["count"] == 1
    jl = "\n".join(json.dumps(o, ensure_ascii=False) for o in [
        {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}]},
        {"instruction": "요약해", "input": "긴 글", "output": "짧은 글"},
        {"prompt": "p", "response": "r"},
        {"conversations": [{"from": "human", "value": "h"}, {"from": "gpt", "value": "g"}]},
        {"nothing": 1}]).encode("utf-8")
    got = llm_data.samples("d.jsonl", jl, llm_data.inspect("d.jsonl", jl))
    assert [s["messages"][-1]["content"] for s in got] == ["a1", "짧은 글", "r", "g"]
    assert got[1]["messages"][0]["content"] == "요약해\n\n긴 글"
    assert llm_data.inspect("x.txt", "아무 글".encode("utf-8"))["error"]   # too short to be a document either
    assert llm_data.inspect("x.txt", "카카오톡".encode("cp949"))["error"]   # old Korean encoding reads


def test_personal_numbers_are_masked():
    t = "전화 010-1234-5678, 02-123-4567, a.b@x.co.kr, 900101-1234567, 카드 1234-5678-9012-3456, 계좌 110-123-456789, 날짜 2024-01-01"
    assert llm_data.mask(t) == ("전화 [전화번호], [전화번호], [이메일], [주민번호], 카드 [카드번호], 계좌 [계좌번호], 날짜 2024-01-01")


def test_llm_engines_and_environment():
    llms = [e for e in ENGINES.values() if e.kind == "llm"]
    assert [e.id for e in llms][:1] == ["qwen3_4b"] and len(llms) == 5
    assert all(e.env == "llm" and e.files == e.id and e.can_train for e in llms)
    spec = envs.SPECS["llm"]
    assert spec["sources"][0]["path"] == "gguf-py" and len(spec["sources"][0]["sha256"]) == 64
    from server import model_files
    for e in llms:
        c = model_files.CATALOG[e.id]
        assert len(c["revision"]) == 40 and model_files.wanted("model-00001-of-00002.safetensors", c)
        assert not model_files.wanted("README.md", c)


def test_training_plan():
    from server.workers.llm_train import plan
    p = plan({}, 500, 12, 4)
    assert p["epochs"] == 3 and p["batch"] == 1 and p["accum"] == 8 and p["max_len"] == 1024 and p["val_n"] == 25
    assert plan({}, 500, 12, 8)["max_len"] == 768
    assert plan({}, 50, 12, 1.7)["epochs"] == 6 and plan({}, 50, 12, 1.7)["batch"] == 2
    assert plan({}, 10, 12, 4)["val_n"] == 0
    p = plan({"epochs": 4, "saves": 2}, 100, 12, 4)
    assert p["save_at"] == [2, 4]


def test_lora_is_folded_into_the_base_weights(tmp_path, monkeypatch):
    import torch
    from safetensors.torch import load_file, save_file
    from server.workers import llm_export
    base = tmp_path / "base"
    base.mkdir()
    (base / "config.json").write_text("{}", encoding="utf-8")
    W = torch.randn(4, 3, dtype=torch.bfloat16)
    V = torch.randn(4, 3, dtype=torch.bfloat16)   # a vision layer with the same tail must stay as it is
    save_file({"language_model.model.layers.0.self_attn.q_proj.weight": W,
               "vision_tower.encoder.layers.0.self_attn.q_proj.weight": V}, str(base / "model.safetensors"))
    ad = tmp_path / "ad"
    ad.mkdir()
    A, B = torch.randn(2, 3), torch.randn(4, 2)
    (ad / "adapter_config.json").write_text(json.dumps({"r": 2, "lora_alpha": 4}), encoding="utf-8")
    save_file({"base_model.model.model.language_model.layers.0.self_attn.q_proj.lora_A.weight": A,
               "base_model.model.model.language_model.layers.0.self_attn.q_proj.lora_B.weight": B},
              str(ad / "adapter_model.safetensors"))
    llm_export.merge(base, ad, tmp_path / "out")
    got = load_file(str(tmp_path / "out" / "model.safetensors"))
    want = (W.float() + 2.0 * (B @ A)).to(torch.bfloat16)
    assert torch.equal(got["language_model.model.layers.0.self_attn.q_proj.weight"], want)
    assert torch.equal(got["vision_tower.encoder.layers.0.self_attn.q_proj.weight"], V)
    assert (tmp_path / "out" / "config.json").exists()


@pytest.fixture
def llm_home(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HOME", tmp_path)
    return tmp_path


def test_chat_streams_through_one_process(llm_home, tmp_path, monkeypatch):
    monkeypatch.setattr(LLM, "todo", lambda self: [])
    monkeypatch.setattr(LLM, "serve_module", "tests.fake_llm_serve")
    monkeypatch.setattr(envs, "python", lambda eid: sys.executable)
    e = ENGINES["qwen3_4b"]
    ck = tmp_path / "epoch-1.json"
    ck.write_text(json.dumps({"adapter": str(tmp_path / "epoch-1")}), encoding="utf-8")
    model = {"system": "친절하게", "checkpoints": [{"name": "1회", "path": str(ck)}]}
    msgs = [{"role": "user", "content": "안녕"}]
    try:
        evs = list(e.chat(model, msgs, {}))
        assert "".join(x.get("delta", "") for x in evs).split() == ["답:", "안녕", "|", "True", "|", "친절하게"]
        assert evs[-1]["done"] and evs[-1]["tokens"] == 6
        first = e._proc
        base = list(e.chat(model, msgs, {"checkpoint": "base", "system": ""}))
        assert base[-1]["text"].split()[3] == "False" and e._proc is first
        with pytest.raises(RuntimeError, match="broken"):
            list(e.chat(model, [{"role": "user", "content": "boom"}], {}))
        assert e.holds_gpu()
        list(ENGINES["qwen3_1_7b"].chat(model, msgs, {}))     # another model: the first one leaves the GPU
        assert not e.holds_gpu() and ENGINES["qwen3_1_7b"].holds_gpu()
    finally:
        e.stop_server()
        ENGINES["qwen3_1_7b"].stop_server()


def test_llm_data_api(tmp_path):
    import requests
    from conftest import start_server
    url, proc = start_server(tmp_path, STUDIO_HF_BASE="http://127.0.0.1:9", PIP_NO_INDEX="1")
    try:
        d = requests.post(url + "/api/llm/data", json={"name": "카톡"}).json()
        files = [("files", ("chat.txt", PC.encode("utf-8"), "text/plain")),
                 ("files", ("faq.csv", "질문,답변\n뭐해,일해\n".encode("utf-8"), "text/csv")),
                 ("files", ("song.mp3", b"x", "audio/mpeg")),
                 ("files", ("note.txt", "그냥 메모".encode("utf-8"), "text/plain"))]
        r = requests.post(url + f"/api/llm/data/{d['id']}/files", files=files).json()
        assert [x["ok"] for x in r["report"]] == [True, True, False, False]
        ds = r["dataset"]
        assert ds["count"] == 3 and ds["need_me"] == []       # the header named the other person
        smp = requests.get(url + f"/api/llm/data/{d['id']}/samples").json()
        assert "[전화번호]" in smp[1]["messages"][-1]["content"]
        ds = requests.patch(url + f"/api/llm/data/{d['id']}", json={"me": {"chat.txt": "홍길동"}, "mask": False}).json()
        smp = requests.get(url + f"/api/llm/data/{d['id']}/samples").json()
        assert smp[0]["messages"][-1]["content"].startswith("고마워") and "010-1234" not in json.dumps(smp)
        assert requests.patch(url + f"/api/llm/data/{d['id']}", json={"me": {"chat.txt": "누구"}}).status_code == 400
        r = requests.patch(url + f"/api/llm/data/{d['id']}/samples/{smp[0]['id']}", json={"include": False}).json()
        assert r["dataset"]["used"] == ds["count"] - 1
        ds = requests.patch(url + f"/api/llm/data/{d['id']}", json={"mask": True}).json()
        assert ds["used"] == ds["count"] - 1                  # what was left out stays out
        assert requests.get(url + "/api/llm/data").json()[0]["id"] == d["id"]

        # the model is not prepared: training says so instead of starting
        r = requests.post(url + "/api/train", json={"name": "나", "engine": "qwen3_4b", "dataset_ids": [d["id"]]})
        assert r.status_code == 400 and "준비" in r.json()["detail"]
        eng = next(e for e in requests.get(url + "/api/engines").json() if e["id"] == "qwen3_4b")
        assert eng["kind"] == "llm" and [t["what"] for t in eng["todo"]] == ["files", "env"]
        assert requests.post(url + "/v1/chat/completions", json={"model": "nope", "messages": []}).status_code == 404
        assert requests.delete(url + f"/api/llm/data/{d['id']}").json()["ok"]
    finally:
        proc.kill()
        proc.wait()
