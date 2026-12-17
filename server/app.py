"""HTTP API + static UI for the studio."""
import atexit
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import advice, audio, config, llm_bases, llm_data, setup, stt, weights
from . import envs
from . import model_files as engine_files   # (model_files() below lists a trained model's weights)
from .engines import ENGINES, load_custom_llms, missing_packages
from .jobs import manager
from .store import inside, new_id, read_json, safe_name, write_json

app = FastAPI(title="학습 스튜디오")


LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}


def _host_name(netloc):
    netloc = (netloc or "").lower()
    if netloc.startswith("["):
        return netloc.split("]")[0] + "]"
    return netloc.split(":")[0]


@app.middleware("http")
async def local_only(request, call_next):
    """Only this app's own window (and its workers) may use the API.

    The server listens on 127.0.0.1, but a web page open in any browser could still send it
    requests (cross-site forms, or DNS rebinding with a hostile domain name), and those could
    delete models or start jobs. Reject requests addressed to another host name, and requests
    a browser marks as coming from another site.
    """
    global SELF_URL
    host = request.headers.get("host", "")
    if _host_name(host) not in LOCAL_HOSTS:
        return JSONResponse({"detail": "이 주소로는 열 수 없습니다."}, status_code=403)
    origin = request.headers.get("origin")
    if origin is not None and origin.split("://", 1)[-1].lower() != host.lower():
        return JSONResponse({"detail": "다른 사이트에서 온 요청은 받지 않습니다."}, status_code=403)
    if request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "다른 사이트에서 온 요청은 받지 않습니다."}, status_code=403)
    SELF_URL = str(request.base_url)
    resp = await call_next(request)
    resp.headers.setdefault("Cache-Control", "no-cache")   # UI files change with app updates
    return resp


SELF_URL = None   # this server's address, learned from the first request (workers call back into it)


def err(code, msg):
    raise HTTPException(code, msg)


@app.on_event("startup")
def recover_interrupted():
    """Jobs live in memory; anything mid-run when the app closed did not finish."""
    for p in config.DATASETS.glob("*/dataset.json"):
        m = read_json(p)
        if m and m.get("status") == "preparing":
            m.update(status="raw", prepare_job=None)
            write_json(p, m)
    for p in config.MODELS.glob("*/model.json"):
        m = read_json(p)
        if not m:
            continue
        changed = False
        if m.get("status") == "training":
            m["status"], changed = "interrupted", True
        if m.get("eval_job"):   # an evaluation that was running: let it be started again
            m.update(eval_job=None, evaluation={"error": "앱이 꺼져서 점검이 멈췄습니다. 다시 점검해 주세요."})
            changed = True
        if changed:
            write_json(p, m)
    manager.recover()


@atexit.register
@app.on_event("shutdown")
def cleanup():
    """Leave nothing running on the GPU after the window closes."""
    manager.shutdown()
    for eng in ENGINES.values():
        stop = getattr(eng, "stop_server", None)
        if stop:
            try:
                stop()
            except Exception:
                pass


# ------------------------------------------------------------------ system
_gpu_cache = {"t": 0, "v": None}


def gpu_info():
    if time.time() - _gpu_cache["t"] < 2:
        return _gpu_cache["v"]
    info = None
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            out = subprocess.run(
                [exe, "--query-gpu=name,memory.total,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.strip().splitlines()[0]
            name, total, used, util = [x.strip() for x in out.split(",")]
            info = {"name": name, "total_gb": round(int(total) / 1024, 1), "used_gb": round(int(used) / 1024, 1),
                    "util": int(util)}
        except Exception:
            info = None
    _gpu_cache.update(t=time.time(), v=info)
    return info


@app.get("/api/system")
def system():
    return {"gpu": gpu_info(), "busy": manager.busy_gpu()}


@app.get("/api/engines")
def engines():
    s, g = config.load_settings(), gpu_info()
    return [e.info(s, g and g["total_gb"]) for e in ENGINES.values()]


@app.get("/api/settings")
def get_settings():
    return config.load_settings()


@app.put("/api/settings")
def put_settings(patch: dict):
    return config.save_settings(patch)


@app.put("/api/settings/ui")
def put_ui(prefs: dict):
    return config.save_ui(prefs)


# ------------------------------------------------------------------ first-run setup
@app.get("/api/setup")
def setup_status():
    g = gpu_info()
    engs = engines()
    pkg = setup.gsv_package(g)
    job = next((j for j in manager.list() if j["kind"] == "setup" and j["status"] in ("queued", "running", "paused")), None)
    return {"checks": setup.checks(g, engs), "package": pkg, "job": job,
            "default_dest": str(config.HOME / "engines")}


@app.get("/api/setup/find")
def setup_find():
    base = ENGINES["gpt_sovits"].BASE.values()
    out = []
    for f in setup.find_gsv():
        missing = [Path(b).name for b in base if not (Path(f) / b).exists()]
        out.append({"path": f, "ready": not missing,
                    "note": "바로 쓸 수 있습니다" if not missing else "v2Pro 기본 모델이 없습니다: " + ", ".join(missing)})
    return {"found": sorted(out, key=lambda x: not x["ready"])}


class UseGsv(BaseModel):
    path: str


@app.post("/api/setup/gsv")
def setup_use(req: UseGsv):
    p = Path(req.path.strip().strip('"'))
    if not setup.is_gsv_folder(p):
        err(400, "이 폴더에서 GPT-SoVITS(api_v2.py)를 찾지 못했습니다. api_v2.py가 들어 있는 폴더를 골라 주세요.")
    s = config.save_settings({"engines": {"gpt_sovits": {"path": str(p.resolve())}}})
    return {"settings": s, "engines": engines()}


class DownloadGsv(BaseModel):
    dest: Optional[str] = None


@app.post("/api/setup/gsv/download")
def setup_download(req: DownloadGsv):
    if any(j["kind"] == "setup" and j["status"] in ("queued", "running", "paused") for j in manager.list()):
        err(400, "이미 내려받는 중입니다.")
    pkg = setup.gsv_package(gpu_info())
    dest = Path(req.dest or config.HOME / "engines")
    dest.mkdir(parents=True, exist_ok=True)
    have = sum(f.stat().st_size for f in dest.glob("*.part")) / 1024 ** 3
    free = shutil.disk_usage(dest).free / 1024 ** 3
    need = pkg["gb"] * 2.4 - have   # the archive, plus what it unpacks to
    if free < need:
        err(400, f"저장 공간이 부족합니다. 내려받고 풀려면 {need:.0f}GB 정도가 필요한데 {free:.0f}GB만 남았습니다. "
                 "다른 드라이브의 폴더를 고르거나 공간을 비워 주세요.")

    def done(job):
        if job.status == "done" and (job.result or {}).get("path"):
            config.save_settings({"engines": {"gpt_sovits": {"path": job.result["path"]}}})

    job = manager.submit("setup", "GPT-SoVITS 설치", ["-m", "server.workers.gsv_download", pkg["url"], str(dest)],
                         meta={"package": pkg["name"]}, on_done=done)
    return job.public()


# ------------------------------------------------------------------ datasets
def ds_dir(ds_id):
    d = config.DATASETS / safe_name(ds_id)
    if not (d / "dataset.json").exists():
        err(404, "데이터를 찾을 수 없습니다")
    return d


def ds_public(meta, models=None):
    meta = dict(meta)
    meta["raw_sec"] = round(sum(f["dur"] for f in meta.get("files", [])), 1)
    if models is not None:
        meta["size_mb"] = dir_mb(config.DATASETS / meta["id"])
        meta["used_by"] = [m["name"] for m in models if meta["id"] in (m.get("datasets") or [])]
    return meta


@app.get("/api/datasets")
def list_datasets():
    out, models = [], all_models()
    for p in config.DATASETS.glob("*/dataset.json"):
        m = read_json(p)
        if m:
            out.append(ds_public(m, models))
    return sorted(out, key=lambda m: -m["created"])


class NewDataset(BaseModel):
    name: str


@app.post("/api/datasets")
def create_dataset(body: NewDataset):
    ds_id = new_id("ds-")
    meta = {"id": ds_id, "name": body.name.strip() or "새 데이터", "created": time.time(),
            "status": "raw", "files": [], "clip_count": 0, "used_sec": 0}
    (config.DATASETS / ds_id / "raw").mkdir(parents=True)
    write_json(config.DATASETS / ds_id / "dataset.json", meta)
    return ds_public(meta)


@app.post("/api/datasets/{ds_id}/files")
async def upload_files(ds_id: str, files: List[UploadFile] = File(...)):
    d = ds_dir(ds_id)
    meta = read_json(d / "dataset.json")
    if meta.get("status") == "preparing":   # the worker has already read the file list
        err(409, "정리하는 중인 데이터입니다. 끝나거나 중단한 뒤에 녹음을 더 넣어 주세요.")
    skipped = []
    for up in files:
        name = safe_name(up.filename, "audio.wav")
        if Path(name).suffix.lower() not in config.AUDIO_EXT:
            skipped.append(name)
            continue
        dst = d / "raw" / name
        i = 1
        while dst.exists():
            dst = d / "raw" / f"{Path(name).stem}_{i}{Path(name).suffix}"
            i += 1
        with open(dst, "wb") as f:
            while chunk := await up.read(1 << 20):
                f.write(chunk)
        try:
            dur = audio.duration(dst)
        except Exception:
            dst.unlink(missing_ok=True)
            skipped.append(name)
            continue
        meta["files"].append({"name": dst.name, "dur": round(dur, 2)})
    meta["status"] = "raw"  # new audio means it needs (re)preparing
    write_json(d / "dataset.json", meta)
    return {"dataset": ds_public(meta), "skipped": skipped}


@app.delete("/api/datasets/{ds_id}")
def delete_dataset(ds_id: str):
    """Delete recordings and clips. Models trained on them keep working: each one's reference
    clip (used when speaking) is copied into the model folder first."""
    d = ds_dir(ds_id)
    meta = read_json(d / "dataset.json") or {}
    job = meta.get("prepare_job") and manager.get(meta["prepare_job"])
    if meta.get("status") == "preparing" and job and job.get("status") in ("queued", "running", "paused"):
        err(409, "정리하는 중인 데이터입니다. 끝나거나 중단한 뒤에 지워 주세요.")
    users = [m for m in all_models() if ds_id in (m.get("datasets") or [])]
    for m in users:
        why = busy(m)
        if why:
            err(409, f"‘{m['name']}’ 모델이 이 데이터를 쓰고 있습니다. " + why)
    root = d.resolve()
    for m in users:
        ref = m.get("ref") or {}
        if ref.get("path") and root in Path(ref["path"]).resolve().parents and Path(ref["path"]).exists():
            md = config.MODELS / m["id"]
            shutil.copyfile(ref["path"], md / "ref.wav")
            m["ref"] = {**ref, "path": str(md / "ref.wav"), "dataset": None}
            write_json(md / "model.json", m)
    freed = dir_mb(d)
    shutil.rmtree(d, ignore_errors=True)
    return {"ok": True, "freed_mb": freed, "models_kept": len(users)}


CLEAN_STEPS = {"vocals": "목소리만 남기기", "dereverb": "울림 줄이기"}


class PrepReq(BaseModel):
    clean: List[str] = []    # recording cleanup before cutting: vocals, dereverb (in that order)


def clean_env(steps):
    """The cleanup runs in GPT-SoVITS's own Python with the separation models it ships with."""
    if not steps:
        return {}
    eng = ENGINES["gpt_sovits"]
    st = config.load_settings()
    root = eng._root(st)
    if not eng.status(st)["ready"]:
        err(400, "녹음 다듬기에는 GPT-SoVITS가 필요합니다. 설정에서 먼저 연결해 주세요.")
    from .workers.uvr_clean import MODELS
    missing = [MODELS[x] for x in steps if not (root / "tools/uvr5/uvr5_weights" / MODELS[x]).exists()]
    if missing:
        err(400, "GPT-SoVITS 폴더에 녹음 다듬기 모델이 없습니다: " + ", ".join(missing))
    return {"GSV_ROOT": str(root), "GSV_PYTHON": eng._python(st, root)}


@app.post("/api/datasets/{ds_id}/prepare")
def prepare(ds_id: str, body: Optional[PrepReq] = None):
    d = ds_dir(ds_id)
    meta = read_json(d / "dataset.json")
    if not meta["files"]:
        err(400, "먼저 녹음 파일을 올려 주세요")
    steps = [x for x in CLEAN_STEPS if x in ((body and body.clean) or [])]
    env = clean_env(steps)
    meta["clean"] = steps

    def done(job):
        m = read_json(d / "dataset.json")
        m["prepare_job"] = None
        if job.status != "done":
            m["status"] = "raw"
        write_json(d / "dataset.json", m)

    job = manager.submit("prepare", f"정리: {meta['name']}", ["-m", "server.workers.prep", ds_id],
                         meta={"dataset_id": ds_id}, on_done=done, env={**env, "STUDIO_CLEAN": ",".join(steps)},
                         before=stt.release)
    meta.update(status="preparing", prepare_job=job.id)
    write_json(d / "dataset.json", meta)
    return job.public()


@app.get("/api/datasets/{ds_id}/clips")
def clips(ds_id: str):
    return read_json(ds_dir(ds_id) / "clips.json", [])


class ClipPatch(BaseModel):
    text: Optional[str] = None
    include: Optional[bool] = None
    checked: Optional[bool] = None   # a person listened and the text is right (what STT training trusts)


@app.patch("/api/datasets/{ds_id}/clips/{cid}")
def patch_clip(ds_id: str, cid: str, body: ClipPatch):
    d = ds_dir(ds_id)
    cl = read_json(d / "clips.json", [])
    for c in cl:
        if c["id"] == cid:
            if body.text is not None:
                c["text"] = body.text.strip()
                c["checked"] = True
                if "check" in c["flags"]:
                    c["flags"].remove("check")  # a person has looked at it now
            if body.checked is not None:
                c["checked"] = body.checked
                if body.checked and "check" in c["flags"]:
                    c["flags"].remove("check")
            if body.include is not None:
                c["include"] = body.include
            write_json(d / "clips.json", cl)
            meta = read_json(d / "dataset.json")
            meta["used_sec"] = round(sum(x["dur"] for x in cl if x["include"]), 1)
            write_json(d / "dataset.json", meta)
            return c
    err(404, "문장을 찾을 수 없습니다")


@app.get("/api/datasets/{ds_id}/clips/{cid}/audio")
def clip_audio(ds_id: str, cid: str):
    p = ds_dir(ds_id) / "clips" / f"{safe_name(cid)}.wav"
    if not p.exists():
        err(404, "소리 파일이 없습니다")
    return FileResponse(p, media_type="audio/wav")


# ------------------------------------------------------------------ LLM data: conversations and Q&A sheets
def llm_dir(did):
    d = config.LLM_DATA / safe_name(did)
    if not (d / "dataset.json").exists():
        err(404, "데이터를 찾을 수 없습니다")
    return d


def llm_rebuild(d):
    """Make the samples again from the files and the choices (whose turns to learn, masking), keeping
    which samples the user left out."""
    meta = read_json(d / "dataset.json")
    old = {x["id"]: x["include"] for x in read_json(d / "samples.json", []) or []}
    out = []
    for f in meta["files"]:
        if f.get("kind") == "doc":    # the pairs the base model wrote from it (workers/llm_qa.py)
            qa = read_json(d / "docs" / f"{f['name']}.qa.json", {}) or {}
            f["qa_done"], f["qa_count"] = len(qa.get("done") or []), len(qa.get("items") or [])
            made = llm_data.doc_samples(qa.get("items") or [], f["name"], masking=meta.get("mask", True))
        else:
            made = llm_data.samples(f["name"], (d / "raw" / f["name"]).read_bytes(), f, masking=meta.get("mask", True))
        for x in made:
            x["include"] = old.get(x["id"], True)
            out.append(x)
    write_json(d / "samples.json", out)
    meta["count"] = len(out)
    meta["used"] = sum(1 for x in out if x["include"])
    meta["need_me"] = [f["name"] for f in meta["files"] if f.get("kind") == "chat" and not f.get("me")]
    write_json(d / "dataset.json", meta)
    return meta


def _qa_job(did, live_only=False):
    """The latest job writing question-answer pairs from this data's documents."""
    js = [j for j in manager.list() if j["kind"] == "qa" and j["meta"].get("dataset") == did]
    if live_only:
        js = [j for j in js if j["status"] in ("queued", "running", "paused")]
    return max(js, key=lambda j: j["created"]) if js else None


def llm_public(meta, models=None):
    meta = dict(meta)
    if models is not None:
        meta["used_by"] = [m["name"] for m in models if meta["id"] in (m.get("datasets") or [])]
    if any(f.get("kind") == "doc" for f in meta["files"]):
        meta["qa_job"] = _qa_job(meta["id"])
    return meta


@app.get("/api/llm/data")
def llm_list():
    models = all_models()
    out = [llm_public(m, models) for m in (read_json(p) for p in config.LLM_DATA.glob("*/dataset.json")) if m]
    return sorted(out, key=lambda m: -m["created"])


@app.post("/api/llm/data")
def llm_create(body: NewDataset):
    did = new_id("ld-")
    meta = {"id": did, "name": body.name.strip() or "새 대화 데이터", "created": time.time(), "files": [],
            "mask": True, "count": 0, "used": 0, "need_me": []}
    (config.LLM_DATA / did / "raw").mkdir(parents=True)
    write_json(config.LLM_DATA / did / "dataset.json", meta)
    return meta


@app.post("/api/llm/data/{did}/files")
async def llm_upload(did: str, files: List[UploadFile] = File(...)):
    d = llm_dir(did)
    meta = read_json(d / "dataset.json")
    report = []
    for up in files:
        name = safe_name(up.filename, "data.txt")
        if Path(name).suffix.lower() not in llm_data.TEXT_EXT:
            report.append({"file": name, "ok": False, "message": "txt, csv, tsv, xlsx, jsonl, pdf, docx, md 파일만 넣을 수 있습니다"})
            continue
        raw = await up.read()
        info = llm_data.inspect(name, raw)
        if info.get("error") or not info["count"]:
            report.append({"file": name, "ok": False, "need_tool": info.get("need_tool"),
                           "message": info.get("error") or "읽을 대화가 없습니다"})
            continue
        dst = d / "raw" / name
        i = 1
        while dst.exists():
            dst = d / "raw" / f"{Path(name).stem}_{i}{Path(name).suffix}"
            i += 1
        dst.write_bytes(raw)
        parts = info.pop("chunks", None)
        if parts is not None:    # a document: its text, cut into chunks, waits for the pairs to be written
            write_json(d / "docs" / f"{dst.name}.json", {"chunks": parts})
        meta["files"].append({"name": dst.name, **info})
        report.append({"file": dst.name, "ok": True, **info})
    write_json(d / "dataset.json", meta)
    return {"dataset": llm_rebuild(d), "report": report}


class LlmDataPatch(BaseModel):
    name: Optional[str] = None
    mask: Optional[bool] = None
    me: Optional[dict] = None      # file name -> the speaker whose turns are learned


@app.patch("/api/llm/data/{did}")
def llm_patch(did: str, body: LlmDataPatch):
    d = llm_dir(did)
    meta = read_json(d / "dataset.json")
    if body.name:
        meta["name"] = body.name.strip()
    if body.mask is not None:
        meta["mask"] = body.mask
    for f in meta["files"]:
        if body.me and f["name"] in body.me:
            who = body.me[f["name"]]
            if who and who not in [n for n, _ in f.get("speakers") or []]:
                err(400, "대화에 없는 사람입니다")
            f["me"] = who or None
    write_json(d / "dataset.json", meta)
    return llm_rebuild(d)


@app.delete("/api/llm/data/{did}/files/{name}")
def llm_remove_file(did: str, name: str):
    d = llm_dir(did)
    meta = read_json(d / "dataset.json")
    if _qa_job(did, live_only=True):
        err(409, "문서로 문답을 만드는 중입니다. 멈춘 뒤에 빼 주세요.")
    meta["files"] = [f for f in meta["files"] if f["name"] != name]
    (d / "raw" / safe_name(name)).unlink(missing_ok=True)
    for x in (f"{safe_name(name)}.json", f"{safe_name(name)}.qa.json"):
        (d / "docs" / x).unlink(missing_ok=True)
    write_json(d / "dataset.json", meta)
    return llm_rebuild(d)


@app.delete("/api/llm/data/{did}")
def llm_delete(did: str):
    d = llm_dir(did)
    if _qa_job(did, live_only=True):
        err(409, "문서로 문답을 만드는 중입니다. 멈춘 뒤에 지워 주세요.")
    shutil.rmtree(d, ignore_errors=True)
    return {"ok": True}


@app.get("/api/llm/data/{did}/samples")
def llm_samples(did: str):
    return read_json(llm_dir(did) / "samples.json", []) or []


class SamplePatch(BaseModel):
    include: bool


@app.patch("/api/llm/data/{did}/samples/{sid}")
def llm_patch_sample(did: str, sid: str, body: SamplePatch):
    d = llm_dir(did)
    items = read_json(d / "samples.json", []) or []
    hit = next((x for x in items if x["id"] == sid), None)
    if not hit:
        err(404, "그런 대화가 없습니다")
    hit["include"] = body.include
    write_json(d / "samples.json", items)
    meta = read_json(d / "dataset.json")
    meta["used"] = sum(1 for x in items if x["include"])
    write_json(d / "dataset.json", meta)
    return {"sample": hit, "dataset": meta}


QA_MODULE = "server.workers.llm_qa"


class QaReq(BaseModel):
    engine: str               # the base model that writes the pairs (the one about to be trained, usually)
    redo: bool = False        # throw away the pairs written so far and start over


@app.post("/api/llm/data/{did}/qa")
def llm_make_qa(did: str, req: QaReq):
    """The base model reads every chunk of this data's documents and writes question-answer pairs.
    Pairs are saved chunk by chunk, so stopping and starting again carries on."""
    d = llm_dir(did)
    meta = read_json(d / "dataset.json")
    if (j := _qa_job(did, live_only=True)):
        return j
    docs = [f for f in meta["files"] if f.get("kind") == "doc"]
    if not docs:
        err(400, "문서가 없습니다. PDF, 워드(docx), 텍스트 문서를 먼저 넣어 주세요.")
    eng = ENGINES.get(req.engine)
    if not eng or eng.kind != "llm":
        err(400, "대화(LLM) 모델을 골라 주세요.")
    st = eng.status(None)
    if not st["ready"]:
        err(400, f"{eng.name}: {st['note']}")
    if req.redo:
        for f in docs:
            (d / "docs" / f"{f['name']}.qa.json").unlink(missing_ok=True)
    elif all(f.get("qa_done", 0) >= f["count"] for f in docs):
        err(400, "모든 조각의 문답을 이미 만들었습니다. 다시 만들려면 ‘처음부터 다시 만들기’를 눌러 주세요.")
    left = sum(f["count"] - (0 if req.redo else f.get("qa_done", 0)) for f in docs)

    def done(job):
        llm_rebuild(d)   # whatever was written, also when stopped halfway

    return manager.submit("qa", f"문답 만들기: {meta['name']}", ["-m", QA_MODULE, str(d / "docs")],
                          meta={"dataset": did, "engine": eng.id, "chunks": left}, on_done=done,
                          before=lambda: (stt.release(), *[e.before_train() for e in ENGINES.values()]),
                          python=str(envs.python(eng.env)), env=eng._env()).public()


@app.post("/api/llm/pdf-tool")
def llm_pdf_tool():
    """Install pypdf (a small reader for PDF text, pure Python) into the studio's own Python."""
    import importlib.util
    importlib.invalidate_caches()
    if importlib.util.find_spec("pypdf"):
        err(400, "이미 설치돼 있습니다.")
    running = next((j for j in manager.list() if j["kind"] == "install" and j["meta"].get("tool") == "pypdf"
                    and j["status"] in ("queued", "running")), None)
    if running:
        return running
    req = [x.split("#")[0].strip() for x in (config.ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()]
    pin = next((r for r in req if r.lower().startswith("pypdf")), "pypdf")
    return manager.submit("install", "PDF 읽기 도구 설치", ["-m", "pip", "install", "--disable-pip-version-check", pin],
                          meta={"tool": "pypdf", "packages": [pin]}).public()


def gather_samples(ids):
    out = []
    for did in ids:
        out += [{"messages": x["messages"], "dataset": did} for x in read_json(llm_dir(did) / "samples.json", []) or []
                if x["include"]]
    return out


# ------------------------------------------------------------------ models
def model_dir(mid):
    d = config.MODELS / safe_name(mid)
    if not (d / "model.json").exists():
        err(404, "모델을 찾을 수 없습니다")
    return d


def dir_mb(d):
    return round(sum(f.stat().st_size for f in Path(d).rglob("*") if f.is_file()) / 1024 ** 2) if Path(d).exists() else 0


def model_files(m):
    """Every file a model needs to speak: its own and imported weights, and what its checkpoints point at."""
    paths = {Path(w["path"]).resolve() for w in m.get("weights", []) if w.get("path")}
    for c in m.get("checkpoints", []):
        paths.add(Path(c["path"]).resolve())
        for v in (read_json(c["path"], {}) or {}).values():
            if isinstance(v, str) and v.lower().endswith((".pth", ".ckpt", ".safetensors", ".pt")):
                paths.add(Path(v).resolve())
    return paths


def all_models():
    return [m for m in (read_json(p) for p in config.MODELS.glob("*/model.json")) if m]


def dependents(mid, only=None):
    """Other models that use files from this model's folder (continued from it, or built on its import)."""
    d = (config.MODELS / mid).resolve()
    out = []
    for m in all_models():
        if m["id"] == mid:
            continue
        used = [p for p in model_files(m) if d in p.parents]
        if used and (only is None or any(p in only for p in used)):
            out.append((m, used))
    return out


def busy(m):
    if m.get("status") == "training":
        return "학습 중인 모델입니다. 학습이 끝나거나 중단한 뒤에 해 주세요."
    j = m.get("eval_job") and manager.get(m["eval_job"])
    if j and j.get("status") in ("queued", "running", "paused"):
        return "중간 결과를 점검하는 중입니다. 끝난 뒤에 해 주세요."
    if _gguf_job(m):
        return "GGUF 파일을 만드는 중입니다. 끝나거나 멈춘 뒤에 해 주세요."
    return None


@app.get("/api/models")
def list_models(source: Optional[str] = None):
    out = [m for m in all_models() if not source or m["source"] == source]
    for m in out:
        m["size_mb"] = dir_mb(config.MODELS / m["id"])
        if m.get("kind") == "stt":
            m["for_prep"] = uses_for_prep(m["id"])
    return sorted(out, key=lambda m: -m["created"])


@app.delete("/api/models/{mid}")
def delete_model(mid: str):
    d = model_dir(mid)
    m = read_json(d / "model.json")
    why = busy(m)
    if why:
        err(409, why)
    deps = dependents(mid)
    if deps:
        err(409, "이 모델에서 이어서 만든 모델이 있어서 지울 수 없습니다: " + ", ".join(x["name"] for x, _ in deps)
            + ". 그 모델을 먼저 지워 주세요.")
    freed = dir_mb(d) + dir_mb(config.OUTPUTS / mid)
    if uses_for_prep(mid):
        stt.release()
        config.save_settings({"whisper_model": config.DEFAULTS["whisper_model"]})
    shutil.rmtree(d, ignore_errors=True)
    shutil.rmtree(config.OUTPUTS / mid, ignore_errors=True)
    return {"ok": True, "freed_mb": freed}


@app.post("/api/models/{mid}/tidy")
def tidy_model(mid: str):
    """Keep only the checkpoint in use and the recommended one; free the rest of the disk space."""
    d = model_dir(mid)
    m = read_json(d / "model.json")
    why = busy(m)
    if why:
        err(409, why)
    cks = m.get("checkpoints") or []
    if not cks:
        err(400, "정리할 중간 결과가 없습니다")
    keep = {m.get("preferred") or cks[-1]["name"], ((m.get("evaluation") or {}).get("advice") or {}).get("best")}
    kept = [c for c in cks if c["name"] in keep]
    before = dir_mb(d)
    needed = model_files({**m, "checkpoints": kept})
    for _, used in dependents(mid):   # never remove what another model relies on
        needed |= set(used)
    for f in list((d / "weights").rglob("*")) if (d / "weights").exists() else []:
        if f.is_file() and f.resolve() not in needed:
            f.unlink()
    for c in cks:
        if c not in kept and Path(c["path"]).resolve() not in needed:
            Path(c["path"]).unlink(missing_ok=True)
            if m.get("kind") in ("stt", "llm") and inside(d, c["path"]):
                shutil.rmtree(Path(c["path"]).with_suffix(""), ignore_errors=True)   # the LoRA adapter
    shutil.rmtree(d / "gsv", ignore_errors=True)   # training-time copies and features
    shutil.rmtree(d / "xtts_run", ignore_errors=True)
    if m.get("kind") in ("stt", "llm"):
        (d / "state.pt").unlink(missing_ok=True)   # only needed to carry on a stopped training
    m["checkpoints"] = kept
    m["tidied"] = time.time()
    write_json(d / "model.json", m)
    return {"model": m, "freed_mb": max(0, before - dir_mb(d))}


@app.get("/api/models/{mid}")
def get_model(mid: str):
    return read_json(model_dir(mid) / "model.json")


class ModelPatch(BaseModel):
    name: Optional[str] = None
    arch: Optional[str] = None
    preferred: Optional[str] = None   # checkpoint to speak with by default; "" = the last one


@app.patch("/api/models/{mid}")
def patch_model(mid: str, body: ModelPatch):
    d = model_dir(mid)
    m = read_json(d / "model.json")
    if body.name:
        m["name"] = body.name
    if body.arch:
        if body.arch not in ENGINES:
            err(400, "알 수 없는 모델 종류입니다")
        m["arch"] = m["engine"] = body.arch
    if body.preferred is not None:
        if body.preferred and body.preferred not in [c["name"] for c in m.get("checkpoints", [])]:
            err(400, "그런 중간 결과가 없습니다")
        m["preferred"] = body.preferred or None
    write_json(d / "model.json", m)
    return m


@app.post("/api/weights/import")
async def import_weights(files: List[UploadFile] = File(...)):
    mid = new_id("w-")
    d = config.MODELS / mid / "files"
    d.mkdir(parents=True)
    report, wlist, detected = [], [], None
    for up in files:
        name = safe_name(up.filename, "weights.bin")
        ext = Path(name).suffix.lower()
        if ext not in config.WEIGHT_EXT | config.CONFIG_EXT:
            report.append({"ok": False, "file": name, "message": "가중치나 설정 파일이 아닙니다"})
            continue
        dst = d / name
        with open(dst, "wb") as f:
            while chunk := await up.read(1 << 20):
                f.write(chunk)
        if ext in config.CONFIG_EXT:
            report.append({"ok": True, "file": name, "kind": "config", "size_mb": round(dst.stat().st_size / 1e6, 2)})
            continue
        r = weights.inspect(dst)
        r["kind"] = "weights"
        report.append(r)
        if not r["ok"]:
            dst.unlink(missing_ok=True)  # never keep a file we refused to open
            continue
        detected = detected or r["detected"]
        role = "gpt" if r.get("detected_label") and "GPT 부분" in r["detected_label"] else "sovits"
        wlist.append({"file": name, "path": str(dst), "role": role})
    if not wlist:
        shutil.rmtree(config.MODELS / mid)
        return {"model": None, "report": report}
    m = {"id": mid, "name": Path(wlist[0]["file"]).stem, "source": "imported", "status": "ready",
         "engine": detected or "", "arch": detected or "", "weights": wlist, "created": time.time(),
         "checkpoints": [], "datasets": [], "report": report}
    write_json(config.MODELS / mid / "model.json", m)
    return {"model": m, "report": report}


class TrainReq(BaseModel):
    name: str
    engine: str
    dataset_ids: List[str] = []
    mode: str = "train"            # train | clone
    base_model_id: Optional[str] = None
    epochs: int = 8
    options: dict = {}             # engine settings from 고급 설정; empty or missing = automatic
    system: Optional[str] = None   # LLM: the instruction given before every conversation


def gather_clips(ds_ids):
    out = []
    for ds_id in ds_ids:
        d = ds_dir(ds_id)
        for c in read_json(d / "clips.json", []):
            if c["include"]:
                out.append({**c, "dataset": ds_id, "path": str(d / "clips" / f"{c['id']}.wav")})
    return out


def pick_reference(clips):
    good = [c for c in clips if not c["flags"] and 3 <= c["dur"] <= 10 and len(c["text"]) >= 5]
    pool = good or [c for c in clips if 3 <= c["dur"] <= 10] or clips
    if not pool:
        return None
    best = max(pool, key=lambda c: c.get("score", -9))
    return {"path": best["path"], "text": best["text"], "clip": best["id"], "dataset": best["dataset"]}


def _thin(points, n=160):
    if len(points) <= n:
        return points
    step = len(points) / n
    return [points[int(i * step)] for i in range(n)] + [points[-1]]


def build_report(job, model, d):
    """What the finished (or stopped) run did, kept with the model so it can be read later."""
    pub = job.public()
    end = pub["ended"] or time.time()
    stages = []
    for i, (name, t0) in enumerate(pub["stage_times"]):
        t1 = pub["stage_times"][i + 1][1] if i + 1 < len(pub["stage_times"]) else end
        if name not in ("시작하는 중", "완료"):
            stages.append([name, round(t1 - t0)])
    summary = {}
    for k, pts in pub["metrics"].items():
        ys = [p[1] for p in pts]
        if len(ys) >= 2:
            k3 = max(1, min(3, len(ys) // 4))   # average a few points at each end: single steps are noisy
            summary[k] = {"first": sum(ys[:k3]) / k3, "last": sum(ys[-k3:]) / k3,
                          "best": min(ys) if not k.endswith("acc") else max(ys), "points": len(ys)}
    # what the model keeps: weights (TTS), adapters per epoch (STT, LLM), the converted model (STT)
    size = sum(f.stat().st_size for sub in ("weights", "ckpt", "ct2") if (d / sub).exists()
               for f in (d / sub).rglob("*") if f.is_file())
    where = config.LLM_DATA if model.get("kind") == "llm" else config.DATASETS
    names = [(read_json(where / safe_name(ds) / "dataset.json") or {}).get("name", ds) for ds in model.get("datasets", [])]
    return {
        "status": pub["status"], "error": pub["error"], "engine": model["engine"],
        "started": pub["started"], "ended": end,
        "duration_sec": round(end - (pub["started"] or end) - job.paused_total),
        "stages": stages, "settings": pub["info"],
        "data": {"clips": model.get("clip_count"), "sec": model.get("train_sec"), "datasets": names},
        "metrics": {k: _thin(v) for k, v in pub["metrics"].items()}, "summary": summary,
        "checkpoints": len(pub["checkpoints"]), "size_mb": round(size / 1024 ** 2), "gpu": pub["gpu"],
        "continued_from": model.get("continued_from"),
    }


@app.post("/api/train")
def train(req: TrainReq):
    eng = ENGINES.get(req.engine)
    if not eng:
        err(400, "알 수 없는 모델입니다")
    if eng.kind == "stt" and (req.mode != "train" or req.base_model_id):
        err(400, "받아쓰기 모델은 새로 학습만 할 수 있습니다.")
    if eng.kind == "llm":
        return train_llm(eng, req)
    info = eng.info(config.load_settings())
    base = read_json(model_dir(req.base_model_id) / "model.json") if req.base_model_id else None
    clips = gather_clips(req.dataset_ids)
    mid = new_id("m-")
    d = config.MODELS / mid
    d.mkdir(parents=True)
    m = {"id": mid, "name": req.name, "engine": req.engine, "kind": eng.kind, "source": req.mode, "status": "ready",
         "datasets": req.dataset_ids, "base_model": req.base_model_id, "created": time.time(),
         "weights": (base or {}).get("weights", []), "ref": pick_reference(clips), "checkpoints": [],
         "clip_count": len(clips), "train_sec": round(sum(c["dur"] for c in clips), 1)}
    if base and base.get("source") == "train":
        last = (base.get("checkpoints") or [{}])[-1].get("name")
        m["continued_from"] = {"id": base["id"], "name": base["name"], "checkpoint": base.get("preferred") or last}

    if req.mode == "clone":
        if not info["can_clone"]:
            shutil.rmtree(d)
            err(400, f"{eng.name}: {info['note']}")
        write_json(d / "model.json", m)
        return {"model": m, "job": None}

    if not info["can_train"]:
        shutil.rmtree(d)
        err(400, f"{eng.name}: {info['note']}")
    need = getattr(eng, "disk_gb", 0)
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    if free < need:   # fail now, not after half an hour when a checkpoint cannot be written
        shutil.rmtree(d)
        err(400, f"저장 공간이 부족합니다. 학습에는 {need}GB 정도가 필요한데 {free:.1f}GB만 남았습니다. "
                 "내 모델에서 안 쓰는 모델을 지우거나 ‘정리’로 중간 결과를 지워 주세요.")
    if not clips:
        shutil.rmtree(d)
        err(400, "학습에 쓸 문장이 없습니다. 데이터를 정리했는지 확인해 주세요.")
    write_json(d / "train_clips.json", clips)
    m["options"] = eng.clean_options({"epochs": req.epochs, **(req.options or {})})
    job = submit_training(eng, d, m, base)
    return {"model": m, "job": job.public()}


def train_llm(eng, req):
    if req.mode != "train" or req.base_model_id:
        err(400, "대화 모델은 새로 학습만 할 수 있습니다.")
    info = eng.info(config.load_settings())
    if not info["can_train"]:
        err(400, f"{eng.name}: {info['note']}")
    for did in req.dataset_ids:
        if _qa_job(did, live_only=True):
            err(409, "문서로 문답을 만드는 중입니다. 다 만든 뒤에 학습해 주세요.")
    samples = gather_samples(req.dataset_ids)
    if len(samples) < 10:
        err(400, f"학습할 대화가 {len(samples)}개뿐입니다. 적어도 10개, 넉넉히는 100개 이상 있으면 좋습니다.")
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    if free < eng.disk_gb:
        err(400, f"저장 공간이 부족합니다. 학습에는 {eng.disk_gb}GB 정도가 필요한데 {free:.1f}GB만 남았습니다.")
    mid = new_id("m-")
    d = config.MODELS / mid
    d.mkdir(parents=True)
    m = {"id": mid, "name": req.name, "engine": eng.id, "kind": "llm", "source": "train", "status": "ready",
         "datasets": req.dataset_ids, "base_model": None, "created": time.time(), "weights": [], "ref": None,
         "checkpoints": [], "clip_count": len(samples), "train_sec": None, "system": (req.system or "").strip()[:4000]}
    write_json(d / "train_clips.json", samples)
    m["options"] = eng.clean_options(req.options or {})
    job = submit_training(eng, d, m, None)
    return {"model": m, "job": job.public()}


def submit_training(eng, d, m, base):
    """Queue the training of model m (folder d). Also used to resume one: the worker then reuses what it saved."""
    opts = m.get("options") or {"epochs": 8}
    spec = eng.train_job(d, d / "train_clips.json", {"epochs": opts.get("epochs", 8), "base": base, "options": opts,
                                                     "system": m.get("system")})
    mid = m["id"]

    def done(job):
        mm = read_json(d / "model.json")
        mm["status"] = {"done": "ready", "canceled": "canceled"}.get(job.status, "failed")
        mm["checkpoints"] = job.checkpoints
        if mm.get("kind") == "stt" and job.status == "done" and job.result:
            mm["stt"] = {k: job.result.get(k) for k in ("best", "base_cer", "cer", "history", "examples", "test_checked")}
        if mm.get("kind") == "llm" and job.status == "done" and job.result:
            mm["llm"] = {k: job.result.get(k) for k in ("best", "base_val", "history", "examples", "skipped")}
        if job.status == "done" and (job.result or {}).get("best") and any(c["name"] == job.result["best"] for c in job.checkpoints):
            mm["preferred"] = job.result["best"]
        mm["report"] = build_report(job, mm, d)
        write_json(d / "model.json", mm)
        if job.status == "done" and eng.kind == "tts":
            start_evaluation(mid)

    m["status"] = "training"
    write_json(d / "model.json", m)
    job = manager.submit("train", f"학습: {m['name']}", spec["args"], meta={"model_id": mid, "engine": m["engine"]},
                         on_done=done, before=lambda: (stt.release(), *[e.before_train() for e in ENGINES.values()]),
                         cwd=spec.get("cwd"), env=spec.get("env"), python=spec.get("python"))
    m["job_id"] = job.id
    write_json(d / "model.json", m)
    return job


@app.post("/api/models/{mid}/resume")
def resume_training(mid: str):
    """Carry on a training that stopped (app closed, failed, or stopped by hand) from its last save."""
    d = model_dir(mid)
    m = read_json(d / "model.json")
    eng = ENGINES.get(m.get("engine"))
    if m.get("status") not in ("interrupted", "failed", "canceled") or m.get("source") != "train":
        err(400, "멈춘 학습만 이어서 할 수 있습니다.")
    if not eng or not getattr(eng, "can_resume", False) or not (d / "train_clips.json").exists():
        err(400, "이 모델은 이어서 학습할 수 없습니다. ‘다시 학습’으로 처음부터 해 주세요.")
    if not eng.info(config.load_settings())["can_train"]:
        err(400, f"{eng.name}: {eng.info(config.load_settings())['note']}")
    base = None
    if m.get("base_model"):
        base = read_json(config.MODELS / safe_name(m["base_model"]) / "model.json")
        if not base:
            err(400, "이어서 학습을 시작했던 원래 모델이 지워져서 이어서 할 수 없습니다. ‘다시 학습’으로 처음부터 해 주세요.")
    need = getattr(eng, "disk_gb", 0)
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    if free < need:
        err(400, f"저장 공간이 부족합니다. {need}GB 정도가 필요한데 {free:.1f}GB만 남았습니다.")
    m["resumed"] = (m.get("resumed") or 0) + 1
    m.pop("report", None)
    job = submit_training(eng, d, m, base)
    return {"model": m, "job": job.public()}


class SpeakReq(BaseModel):
    text: str
    speed: float = 1.0
    checkpoint: Optional[str] = None   # checkpoint name, "base" for before training, None = preferred/latest
    eval_name: Optional[str] = None    # internal: save into the model's eval folder (checkpoint scoring)


@app.post("/api/models/{mid}/speak")
def speak(mid: str, req: SpeakReq):
    d = model_dir(mid)
    m = read_json(d / "model.json")
    eng = ENGINES.get(m["engine"])
    if not eng:
        err(400, "이 모델의 종류를 먼저 골라 주세요")
    if eng.kind != "tts":
        err(400, "이 모델은 말하지 않습니다. 받아쓰기(STT)나 대화(LLM)로 써 보세요.")
    text = req.text.strip()[:500]
    if not text:
        err(400, "읽을 문장을 입력해 주세요")
    cks = m.get("checkpoints") or []
    if not cks and m.get("job_id"):  # still training: use what the job has saved so far
        cks = (manager.get(m["job_id"]) or {}).get("checkpoints") or []
    want = req.checkpoint if req.checkpoint is not None else m.get("preferred")
    opts = {"speed": max(0.5, min(2.0, req.speed)), "checkpoint": want, "checkpoints": cks}
    if m["engine"] == "demo":
        if want == "base":
            opts["quality"] = 0.15
        else:
            ck = next((c for c in cks if c["name"] == want), cks[-1] if cks else None)
            opts["quality"] = (read_json(ck["path"], {}) or {}).get("quality", 1.0) if ck else 0.6
    if req.eval_name:
        out_dir = d / "eval"
        out = out_dir / f"{safe_name(req.eval_name)}.wav"
    else:
        out_dir = config.OUTPUTS / mid
        out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{new_id()[-6:]}.wav"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        eng.synth(m, text, opts, out)
    except Exception as e:
        err(500, f"음성을 만들지 못했습니다: {e}")
    res = {"url": f"/api/outputs/{mid}/{out.name}", "file": out.name, "sec": round(audio.duration(out), 2),
           "checkpoint": want}
    if req.eval_name:
        res.update(url=f"/api/models/{mid}/eval/{out.name}", path=str(out), quality=opts.get("quality"))
    return res


@app.get("/api/models/{mid}/eval/{name}")
def eval_file(mid: str, name: str):
    p = model_dir(mid) / "eval" / safe_name(name)
    if not p.exists():
        err(404, "파일이 없습니다")
    return FileResponse(p, media_type="audio/wav")


def start_evaluation(mid):
    """Score each checkpoint on unseen sentences, then attach a recommendation to the model."""
    d = config.MODELS / mid
    m = read_json(d / "model.json")
    if not SELF_URL or not m.get("checkpoints"):
        return None
    eng = ENGINES[m["engine"]]
    env = {"STUDIO_URL": SELF_URL}
    st = config.load_settings()
    gsv = ENGINES["gpt_sovits"]
    if gsv.status(st)["ready"]:
        root = gsv._root(st)
        env.update(GSV_ROOT=str(root), GSV_PYTHON=gsv._python(st, root))

    def done(job):
        mm = read_json(d / "model.json")
        ev = read_json(d / "evaluation.json") if job.status == "done" else None
        mm["eval_job"] = None
        if ev:
            info = ENGINES[mm["engine"]].info(config.load_settings())
            ev["advice"] = advice.recommend(ev, mm, info)
            write_json(d / "evaluation.json", ev)
            mm["evaluation"] = ev
        else:
            mm["evaluation"] = {"error": job.error or "점검하지 못했습니다"}
        write_json(d / "model.json", mm)

    job = manager.submit("eval", f"점검: {m['name']}", ["-m", "server.workers.evaluate", mid],
                         meta={"model_id": mid, "engine": m["engine"]}, on_done=done, env=env)
    m["eval_job"], m["evaluation"] = job.id, None
    write_json(d / "model.json", m)
    return job


@app.post("/api/models/{mid}/evaluate")
def evaluate(mid: str):
    m = read_json(model_dir(mid) / "model.json")
    if m.get("status") != "ready" or not m.get("checkpoints"):
        err(400, "학습을 끝낸 모델만 점검할 수 있습니다")
    job = start_evaluation(mid)
    if not job:
        err(500, "점검을 시작하지 못했습니다")
    return job.public()


@app.get("/api/outputs/{mid}/{name}")
def output_file(mid: str, name: str):
    p = config.OUTPUTS / safe_name(mid) / safe_name(name)
    if not inside(config.OUTPUTS, p) or not p.exists():
        err(404, "파일이 없습니다")
    return FileResponse(p, media_type="audio/wav")


class ExportReq(BaseModel):
    checkpoint: Optional[str] = None   # None = the one in use (preferred or last)


GSV_HOWTO = """이 폴더는 학습 스튜디오에서 내보낸 GPT-SoVITS ({version}) 목소리입니다.

[GPT-SoVITS 웹 UI에서 쓰기]
1. {sovits_line}
2. {gpt_line}
3. 웹 UI의 추론(TTS) 화면에서 두 모델을 고르고 새로고침하세요.
4. 참고 음성에 reference.wav를, 참고 문장에 reference.txt의 내용을 넣으세요. 언어: {lang}

[api_v2.py로 쓰기]
GET /set_sovits_weights?weights_path=<sovits 파일 경로>
GET /set_gpt_weights?weights_path=<gpt 파일 경로>
GET /tts?text=...&text_lang={lang}&ref_audio_path=<reference.wav 경로>&prompt_text=<reference.txt 내용>&prompt_lang={lang}

다른 사람의 목소리라면 본인의 동의 없이 공유하거나 쓰지 마세요.
"""


@app.post("/api/models/{mid}/export")
def export_model(mid: str, req: ExportReq):
    import zipfile
    d = model_dir(mid)
    m = read_json(d / "model.json")
    if m["engine"] == "demo":
        err(400, "데모 엔진 모델은 실제 목소리 파일이 없어서 내보낼 수 없습니다")
    if m["engine"] != "gpt_sovits":
        err(400, "이 종류의 모델은 아직 내보내기를 지원하지 않습니다")
    eng = ENGINES["gpt_sovits"]
    st = config.load_settings()
    root = eng._root(st)
    cks = m.get("checkpoints") or []
    want = req.checkpoint or m.get("preferred") or (cks[-1]["name"] if cks else None)
    pair = eng._pair(m, {"checkpoint": want, "checkpoints": cks}, root or Path("."))
    ref = m.get("ref") or {}
    out_dir = config.HOME / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = safe_name(f"{m['name']}-{want or '기본'}".replace("/", "of").replace(" ", "_"))
    out = out_dir / f"{stem}.zip"
    base_files = {k: (root / v).resolve() for k, v in eng.BASE.items()} if root else {}
    lines = {}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for role, folder in (("sovits", f"SoVITS_weights_v2Pro"), ("gpt", "GPT_weights_v2Pro")):
            src = Path(pair[role]).resolve()
            if base_files.get(role) == src:   # untrained part: everyone with GPT-SoVITS already has it
                lines[role] = f"{role.upper()} 모델은 GPT-SoVITS 기본 모델({src.name})을 그대로 고르세요."
                continue
            # name the files after the model, so they are recognisable (and unique) in GPT-SoVITS's lists
            arc = f"{role}/{stem}_{role}{src.suffix}"
            z.write(src, arc)
            lines[role] = f"{arc} 파일을 GPT-SoVITS 폴더의 {folder} 폴더에 복사하세요."
        if ref.get("path") and Path(ref["path"]).exists():
            z.write(ref["path"], "reference.wav")
            z.writestr("reference.txt", ref.get("text", ""))
        lang = st.get("language", "ko")
        z.writestr("사용법.txt", GSV_HOWTO.format(version="v2Pro", sovits_line=lines["sovits"], gpt_line=lines["gpt"], lang=lang))
        row = next((r for r in ((m.get("evaluation") or {}).get("rows") or []) if r["name"] == want), None)
        z.writestr("info.json", json.dumps({
            "name": m["name"], "engine": "GPT-SoVITS v2Pro", "checkpoint": want, "created": m.get("created"),
            "settings": (m.get("report") or {}).get("settings"), "data": (m.get("report") or {}).get("data"),
            "evaluation": row and {"clarity": round(1 - row["cer"], 3), "similarity": row.get("sim")},
            "made_with": "Train Studio (Apache-2.0)",
        }, ensure_ascii=False, indent=2))
    if hasattr(os, "startfile") and not os.environ.get("STUDIO_NO_REVEAL"):
        subprocess.Popen(["explorer", "/select,", str(out)])
    return {"path": str(out), "size_mb": round(out.stat().st_size / 1024 ** 2), "checkpoint": want}


@app.post("/api/models/{mid}/reveal")
def reveal(mid: str):
    d = model_dir(mid)
    target = config.OUTPUTS / mid if (config.OUTPUTS / mid).exists() else d
    if hasattr(os, "startfile") and not os.environ.get("STUDIO_NO_REVEAL"):
        os.startfile(str(target))
    return {"path": str(target)}


# ------------------------------------------------------------------ jobs
@app.get("/api/jobs")
def jobs(active: bool = False):
    """All jobs, or with ?active=1 only those queued, running or paused, without their logs and charts."""
    if not active:
        return manager.list()
    keep = ("id", "kind", "title", "status", "pct", "stage", "eta_sec", "meta")
    return [{k: j[k] for k in keep} for j in manager.list() if j["status"] in ("queued", "running", "paused")]


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    return manager.get(safe_name(job_id)) or err(404, "작업을 찾을 수 없습니다")


@app.post("/api/jobs/{job_id}/{action}")
def job_action(job_id: str, action: str):
    fn = {"pause": manager.pause, "resume": manager.resume, "cancel": manager.cancel}.get(action)
    if not fn:
        err(400, "알 수 없는 동작입니다")
    return fn(job_id) or err(404, "작업을 찾을 수 없습니다")


# ------------------------------------------------------------------ local API for other programs
# Speak with a trained voice from a script or another app on this PC while the studio is open.
# Same local-only rules as the rest of the API (see local_only): web pages on other sites cannot call it.
def api_model(key):
    ms = all_models()
    m = next((x for x in ms if x["id"] == key), None)
    if not m:
        same = [x for x in ms if x["name"] == key]
        if len(same) > 1:
            err(409, f"‘{key}’라는 이름의 모델이 {len(same)}개입니다. id로 불러 주세요: "
                     + ", ".join(x["id"] for x in same))
        m = same[0] if same else None
    if not m:
        err(404, f"‘{key}’ 모델을 찾지 못했습니다. GET /v1/models 로 이름과 id를 확인해 주세요.")
    if m.get("status") != "ready":
        err(409, f"‘{m['name']}’ 모델은 아직 쓸 수 없습니다 (지금 상태: {m.get('status')}).")
    return m


@app.get("/v1/models")
def v1_models():
    out = []
    for m in sorted(all_models(), key=lambda x: -x.get("created", 0)):
        if m.get("status") != "ready":
            continue
        names = [c["name"] for c in m.get("checkpoints") or []]
        out.append({"id": m["id"], "name": m["name"], "kind": m.get("kind", "tts"), "engine": m["engine"], "source": m.get("source"),
                    "checkpoint": m.get("preferred") or (names[-1] if names else None), "checkpoints": names})
    return out


class V1Speak(BaseModel):
    model: str                         # model id or name
    text: str
    speed: float = 1.0
    checkpoint: Optional[str] = None   # default: the one chosen in the app (or the last)


def v1_speak(req):
    m = api_model(req.model)
    r = speak(m["id"], SpeakReq(text=req.text, speed=req.speed, checkpoint=req.checkpoint))
    return FileResponse(config.OUTPUTS / m["id"] / r["file"], media_type="audio/wav", filename=r["file"])


@app.post("/v1/tts")
def v1_tts(req: V1Speak):
    return v1_speak(req)


@app.get("/v1/tts")
def v1_tts_get(model: str, text: str, speed: float = 1.0, checkpoint: Optional[str] = None):
    """The same as POST, for trying it from a browser's address bar."""
    return v1_speak(V1Speak(model=model, text=text, speed=speed, checkpoint=checkpoint))


# ------------------------------------------------------------------ LLM: base models the user adds
class BaseReq(BaseModel):
    source: str          # folder | hub
    where: str           # the folder's path, or the repository ("Org/Name" or its address)
    name: str = ""


def _inspect_base(req):
    try:
        if req.source == "folder":
            return llm_bases.inspect_folder(req.where)
        if req.source == "hub":
            return llm_bases.inspect_repo(req.where)
    except ValueError as e:
        err(400, str(e))
    err(400, "폴더나 Hugging Face 중 하나를 골라 주세요.")


@app.post("/api/llm/bases/check")
def check_llm_base(req: BaseReq):
    """Look at a model before adding it: can it be trained here, how big is it, what does it need."""
    r = _inspect_base(req)
    g = gpu_info()
    return {**r, "fits_gpu": None if not g else g["total_gb"] + 0.5 >= r["vram_gb"]}


@app.post("/api/llm/bases")
def add_llm_base(req: BaseReq):
    """Add a checked model to the LLM list. A repository is downloaded with the model's ‘준비하기’ later."""
    r = _inspect_base(req)
    try:
        e = llm_bases.add(r, req.name)
    except ValueError as ex:
        err(400, str(ex))
    load_custom_llms()
    g = gpu_info()
    return ENGINES[e["id"]].info(config.load_settings(), g and g["total_gb"])


@app.delete("/api/llm/bases/{eid}")
def remove_llm_base(eid: str):
    """Take an added model off the list. Downloaded files go too; a folder on the PC is left as it is."""
    e = llm_bases.find(eid)
    if not e:
        err(404, "직접 추가한 모델이 아닙니다.")
    used = [m["name"] for m in all_models() if m.get("engine") == eid]
    if used:
        err(409, f"이 모델로 만든 결과가 있습니다 ({', '.join(used[:3])}{' 외' if len(used) > 3 else ''}). 내 모델에서 먼저 지워 주세요.")
    if any(j["meta"].get("engine") == eid and j["status"] in ("queued", "running", "paused") for j in manager.list()):
        err(409, "이 모델로 하는 작업이 아직 진행 중입니다. 끝나거나 멈춘 뒤에 빼 주세요.")
    freed = engine_files.remove(eid) if e["source"] == "hub" else 0
    llm_bases.remove(eid)
    load_custom_llms()
    return {"ok": True, "freed_mb": freed}


# ------------------------------------------------------------------ LLM: chat, GGUF export, Ollama
def _llm(mid):
    m = read_json(model_dir(mid) / "model.json")
    eng = ENGINES.get(m.get("engine"))
    if not eng or eng.kind != "llm":
        err(400, "대화(LLM) 모델이 아닙니다.")
    return m, eng


def _clean_messages(msgs):
    out = []
    for x in msgs or []:
        role, content = x.get("role"), x.get("content")
        if isinstance(content, list):   # OpenAI's content parts: keep the text
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            if out and out[-1]["role"] == role:
                out[-1]["content"] += "\n" + content
            else:
                out.append({"role": role, "content": content})
    out = out[-40:]   # a long chat keeps its latest turns
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        err(400, "마지막 메시지는 사용자의 말이어야 합니다.")
    return out


class ChatReq(BaseModel):
    messages: List[dict]
    checkpoint: Optional[str] = None     # "base" = before training, None = the recommended one
    temperature: float = 0.7
    max_new_tokens: int = 400
    system: Optional[str] = None         # None = the model's own instruction


def _chat_opts(req):
    o = {"checkpoint": req.checkpoint, "temperature": max(0.0, min(1.5, req.temperature)),
         "max_new_tokens": max(16, min(2048, req.max_new_tokens))}
    if req.system is not None:
        o["system"] = req.system
    return o


@app.post("/api/models/{mid}/chat")
def chat(mid: str, req: ChatReq):
    """Streams the answer as JSON lines: {"delta"} while it is written, then {"done", "text", ...} or {"error"}."""
    m, eng = _llm(mid)
    msgs = _clean_messages(req.messages)

    def lines():
        try:
            for ev in eng.chat(m, msgs, _chat_opts(req)):
                yield json.dumps(ev, ensure_ascii=False) + "\n"
        except Exception as e:
            yield json.dumps({"error": str(e)[:400]}, ensure_ascii=False) + "\n"
    return StreamingResponse(lines(), media_type="application/x-ndjson")


def _gguf_job(m):
    j = m.get("gguf_job") and manager.get(m["gguf_job"])
    return j if j and j.get("status") in ("queued", "running", "paused") else None


@app.post("/api/models/{mid}/gguf")
def export_gguf(mid: str):
    d = model_dir(mid)
    m, eng = _llm(mid)
    if (j := _gguf_job(m)):
        return j
    why = busy(m)
    if why:
        err(409, why)
    adapter = eng._ckpt(m, {})
    if not adapter:
        err(400, "학습한 결과가 없습니다.")
    st = eng.status(None)
    if not st["ready"]:
        err(400, st["note"])
    base_gb = eng.base_gb()
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    if free < base_gb * 1.6 + 1:   # the merged copy for a moment, then the 8-bit file (about half)
        err(400, f"저장 공간이 부족합니다. {base_gb * 1.6:.0f}GB 정도가 필요한데 {free:.1f}GB만 남았습니다.")
    out = d / "gguf"
    want = m.get("preferred") or (m.get("checkpoints") or [{}])[-1].get("name")

    def done(job):
        mm = read_json(d / "model.json")
        if job.status == "done" and job.result:
            mm["gguf"] = {**job.result, "checkpoint": want, "made": time.time()}
        write_json(d / "model.json", mm)

    job = manager.submit("export", f"GGUF 만들기: {m['name']}",
                         ["-m", "server.workers.llm_export", adapter, str(out), f"studio-{mid}"],
                         meta={"model_id": mid, "engine": eng.id}, on_done=done,
                         before=lambda: (stt.release(), *[e.before_train() for e in ENGINES.values()]),
                         python=str(envs.python(eng.env)),
                         env={**eng._env(), "LLM_SYSTEM": m.get("system") or "",
                              "LLAMA_CPP": str(envs.source_dir(eng.env, "llama.cpp"))})
    m["gguf_job"] = job.id
    write_json(d / "model.json", m)
    return job.public()


@app.post("/api/models/{mid}/gguf/reveal")
def reveal_gguf(mid: str):
    m, _ = _llm(mid)
    g = (m.get("gguf") or {}).get("gguf")
    if not g or not Path(g).exists():
        err(404, "아직 GGUF 파일을 만들지 않았습니다.")
    if hasattr(os, "startfile") and not os.environ.get("STUDIO_NO_REVEAL"):
        subprocess.Popen(["explorer", "/select,", g])
    return {"path": g}


def find_ollama():
    exe = shutil.which("ollama")
    if exe:
        return exe
    p = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return str(p) if p.exists() else None


@app.post("/api/models/{mid}/ollama")
def to_ollama(mid: str):
    m, _ = _llm(mid)
    g = m.get("gguf") or {}
    if not g.get("modelfile") or not Path(g["modelfile"]).exists():
        err(400, "먼저 GGUF 파일을 만들어 주세요.")
    exe = find_ollama()
    name = f"studio-{mid.lower()}"
    cmd = f'ollama create {name} -f "{g["modelfile"]}"'
    if not exe:
        err(400, "Ollama가 설치돼 있지 않습니다. ollama.com에서 설치한 뒤 다시 눌러 주세요. "
                 f"직접 하려면 터미널에서: {cmd}")
    try:
        r = subprocess.run([exe, "create", name, "-f", g["modelfile"]], cwd=str(Path(g["modelfile"]).parent),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        err(500, "Ollama에 등록하는 데 너무 오래 걸립니다. Ollama가 켜져 있는지 확인해 주세요.")
    if r.returncode != 0:
        err(500, "Ollama에 등록하지 못했습니다: " + (r.stderr or r.stdout).strip()[-300:])
    d = model_dir(mid)
    mm = read_json(d / "model.json")
    mm["ollama"] = name
    write_json(d / "model.json", mm)
    return {"name": name, "run": f"ollama run {name}"}


class V1Chat(BaseModel):
    model: str
    messages: List[dict]
    stream: bool = False
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    checkpoint: Optional[str] = None   # studio extra: "base" or a checkpoint name


@app.post("/v1/chat/completions")
def v1_chat(req: V1Chat):
    """Shaped like OpenAI's chat endpoint, so its client libraries work with base_url pointed here.
    A system message in the request replaces the model's own instruction."""
    m = api_model(req.model)
    _, eng = _llm(m["id"])
    system = next((x.get("content") for x in req.messages if x.get("role") == "system"), None)
    msgs = _clean_messages(req.messages)
    opts = _chat_opts(ChatReq(messages=msgs, checkpoint=req.checkpoint, temperature=req.temperature,
                              max_new_tokens=req.max_tokens or 400, system=system))
    cid, made = f"chatcmpl-{new_id()}", int(time.time())

    def chunk(delta, finish=None):
        return {"id": cid, "object": "chat.completion.chunk", "created": made, "model": m["id"],
                "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}

    if req.stream:
        def sse():
            yield "data: " + json.dumps(chunk({"role": "assistant"}), ensure_ascii=False) + "\n\n"
            try:
                for ev in eng.chat(m, msgs, opts):
                    if "delta" in ev:
                        yield "data: " + json.dumps(chunk({"content": ev["delta"]}), ensure_ascii=False) + "\n\n"
                yield "data: " + json.dumps(chunk({}, "stop"), ensure_ascii=False) + "\n\n"
            except Exception as e:
                yield "data: " + json.dumps({"error": {"message": str(e)[:400]}}, ensure_ascii=False) + "\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(sse(), media_type="text/event-stream")
    try:
        last = next(ev for ev in eng.chat(m, msgs, opts) if ev.get("done"))
    except Exception as e:
        err(500, f"답변하지 못했습니다: {e}")
    return {"id": cid, "object": "chat.completion", "created": made, "model": m["id"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": last["text"]}, "finish_reason": "stop"}],
            "usage": {"completion_tokens": last.get("tokens") or 0}}


# ------------------------------------------------------------------ model files for engines not connected yet
def _mf_job(eid):
    return next((j for j in manager.list() if j["kind"] == "download" and j["meta"].get("engine") == eid
                 and j["status"] in ("queued", "running", "paused")), None)


def _mf_id(eid):
    if eid not in engine_files.CATALOG:
        err(404, "받을 수 있는 모델 파일이 아닙니다")
    return eid


@app.get("/api/model-files")
def list_model_files():
    return [{**engine_files.public(eid), "job": _mf_job(eid)} for eid in engine_files.CATALOG]


@app.post("/api/model-files/{eid}/download")
def download_model_files(eid: str):
    """Download (or carry on downloading) one engine's model files. Nothing is loaded or run."""
    eid = _mf_id(eid)
    running = _mf_job(eid)
    if running:
        return running
    spec = engine_files.CATALOG[eid]
    left = spec["gb"] - engine_files.disk_mb(eid) / 1024
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    if left > free - 1:
        err(400, f"저장 공간이 부족합니다. {left:.1f}GB 정도가 더 필요한데 {free:.1f}GB만 남았습니다.")
    return manager.submit("download", f"모델 파일 받기: {spec['name']}", ["-m", "server.workers.hf_download", eid],
                          meta={"engine": eid}).public()


@app.delete("/api/model-files/{eid}")
def delete_model_files(eid: str):
    eid = _mf_id(eid)
    if _mf_job(eid):
        err(409, "내려받는 중입니다. 먼저 멈춘 뒤에 지워 주세요.")
    return {"ok": True, "freed_mb": engine_files.remove(eid)}


@app.post("/api/model-files/{eid}/reveal")
def reveal_model_files(eid: str):
    d = engine_files.folder(_mf_id(eid))
    if not d.exists():
        err(404, "아직 받은 파일이 없습니다")
    if hasattr(os, "startfile") and not os.environ.get("STUDIO_NO_REVEAL"):
        os.startfile(str(d))
    return {"path": str(d)}


# ------------------------------------------------------------------ STT: tools, transcribing, using a trained model
def uses_for_prep(mid):
    """True when data preparation transcribes with this trained model."""
    w = config.load_settings().get("whisper_model") or ""
    try:
        return Path(w).resolve() == (config.MODELS / safe_name(mid) / "ct2").resolve()
    except OSError:
        return False


@app.post("/api/stt/install")
def stt_install():
    """Install what Whisper fine-tuning needs into the studio's own Python (a few hundred MB, once)."""
    miss = missing_packages()
    if not miss:
        err(400, "이미 설치돼 있습니다.")
    running = [j for j in manager.list() if j["kind"] == "install" and not j["meta"].get("engine") and not j["meta"].get("tool")
               and j["status"] in ("queued", "running")]
    if running:
        return running[0]
    req = [line.split("#")[0].strip() for line in (config.ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()]
    pins = [r for r in req if r and any(r.lower().startswith(n) for n in miss)] or miss
    return manager.submit("install", "받아쓰기 학습 도구 설치", ["-m", "pip", "install", "--disable-pip-version-check", *pins],
                          meta={"packages": pins}).public()


# ------------------------------------------------------------------ getting a model ready: one button per model
@app.post("/api/engines/{eid}/prepare")
def prepare_engine(eid: str):
    """Start everything this model still needs on this PC, in order: its files, then its own environment
    (or the GPT-SoVITS package, or Whisper's training tools). Each part is its own resumable job."""
    eng = ENGINES.get(eid)
    if not eng or getattr(eng, "planned", False):
        err(404, "준비할 수 있는 모델이 아닙니다")
    if eid == "gpt_sovits":
        running = next((j for j in manager.list() if j["kind"] == "setup" and j["status"] in ("queued", "running", "paused")), None)
        return {"jobs": [running or setup_download(DownloadGsv())]}
    if eid == "whisper":
        return {"jobs": [stt_install()]}
    need = 0.0
    if eng.files and engine_files.state(eng.files)[0] != "ready" and not _mf_job(eng.files):
        need += engine_files.CATALOG[eng.files]["gb"] - engine_files.disk_mb(eng.files) / 1024
    if eng.env and envs.state(eng.env) != "ready" and not _env_job(eng.env):
        need += envs.SPECS[eng.env]["gb"]
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    if need and free < need + 1:
        err(400, f"저장 공간이 부족합니다. {need:.1f}GB 정도가 필요한데 {free:.1f}GB만 남았습니다.")
    jobs = []
    if eng.files and engine_files.state(eng.files)[0] != "ready":
        jobs.append(download_model_files(eng.files))
    if eng.env and envs.state(eng.env) != "ready":
        jobs.append(_env_job(eng.env) or install_env(eng.env))
    if not jobs:
        err(400, "이미 준비돼 있습니다.")
    return {"jobs": jobs}


# ------------------------------------------------------------------ a connected model's own Python environment
def _env_job(eid):
    return next((j for j in manager.list() if j["kind"] == "install" and j["meta"].get("engine") == eid
                 and j["status"] in ("queued", "running", "paused")), None)


@app.get("/api/envs")
def list_envs():
    return [{**envs.public(eid), "job": _env_job(eid)} for eid in envs.SPECS]


@app.post("/api/envs/{eid}/install")
def install_env(eid: str):
    """Make (or finish making) one model's Python environment. Downloads its pinned packages."""
    if eid not in envs.SPECS:
        err(404, "설치할 수 있는 실행 도구가 아닙니다")
    running = _env_job(eid)
    if running:
        return running
    if envs.state(eid) == "ready":
        err(400, "이미 설치돼 있습니다.")
    need = envs.SPECS[eid]["gb"]
    free = shutil.disk_usage(config.HOME).free / 1024 ** 3
    if free < need + 1:
        err(400, f"저장 공간이 부족합니다. {need}GB 정도가 필요한데 {free:.1f}GB만 남았습니다.")
    return manager.submit("install", f"실행 도구 설치: {envs.SPECS[eid]['name']}", ["-m", "server.workers.env_install", eid],
                          meta={"engine": eid}).public()


@app.delete("/api/envs/{eid}")
def remove_env(eid: str):
    if eid not in envs.SPECS:
        err(404, "설치할 수 있는 실행 도구가 아닙니다")
    if _env_job(eid):
        err(409, "설치하는 중입니다. 먼저 멈춘 뒤에 지워 주세요.")
    for e in ENGINES.values():
        if e.env == eid:
            e.before_train()   # its speaking process holds files in the folder
    d = envs.folder(eid)
    mb = round(sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1024 ** 2) if d.exists() else 0
    shutil.rmtree(d, ignore_errors=True)
    return {"ok": True, "freed_mb": mb}


def _stt_model(mid):
    """(model json, folder to load) for a trained STT model id; ("", None) means the base model."""
    if not mid or mid == "base":
        return None, None
    m = read_json(model_dir(mid) / "model.json")
    if m.get("kind") != "stt":
        err(400, "받아쓰기(STT) 모델이 아닙니다.")
    path = stt.model_path(m)
    if not path:
        err(409, f"‘{m['name']}’ 모델은 아직 쓸 수 없습니다 (지금 상태: {m.get('status')}).")
    return m, path


async def _upload_tmp(file):
    tmp_dir = config.HOME / "tmp"
    tmp_dir.mkdir(exist_ok=True)
    name = safe_name(file.filename, "audio.wav")
    if Path(name).suffix.lower() not in config.AUDIO_EXT:
        err(400, "소리 파일(wav, mp3, m4a, flac 등)을 넣어 주세요.")
    dst = tmp_dir / f"{new_id()}{Path(name).suffix.lower()}"
    size = 0
    with open(dst, "wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > 300 * 1024 ** 2:
                f.close()
                dst.unlink(missing_ok=True)
                err(413, "파일이 너무 큽니다 (300MB까지).")
            f.write(chunk)
    return dst


def _run_stt(src, path, hotwords=None, language=None):
    try:
        return stt.transcribe(src, path, gpu=not manager.busy_gpu(), language=language, hotwords=hotwords)
    except HTTPException:
        raise
    except Exception as e:
        err(500, f"받아쓰지 못했습니다: {e}")
    finally:
        Path(src).unlink(missing_ok=True)


@app.post("/api/stt/transcribe")
async def stt_transcribe(file: UploadFile = File(...), model_id: str = Form(""), hotwords: str = Form("")):
    _, path = _stt_model(model_id)
    src = await _upload_tmp(file)
    return _run_stt(src, path, hotwords)


class UseForPrep(BaseModel):
    on: bool = True


@app.post("/api/models/{mid}/use-for-prep")
def use_for_prep(mid: str, body: UseForPrep):
    """Prepare new data (cut and transcribe recordings) with this trained model, or go back to the default."""
    if body.on:
        _, path = _stt_model(mid)
        s = config.save_settings({"whisper_model": str(path)})
    else:
        s = config.save_settings({"whisper_model": config.DEFAULTS["whisper_model"]})
    stt.release()
    return s


@app.post("/v1/audio/transcriptions")
async def v1_transcriptions(file: UploadFile = File(...), model: str = Form("base"), language: str = Form(""),
                            prompt: str = Form(""), response_format: str = Form("json")):
    """Shaped like OpenAI's endpoint, so its client libraries work with base_url pointed here.
    model: a trained STT model's id or name, or base / whisper-1 for the studio's default model."""
    path = None
    if model not in ("", "base", "whisper-1"):
        m = api_model(model)
        _, path = _stt_model(m["id"])
    src = await _upload_tmp(file)
    r = _run_stt(src, path, hotwords=prompt, language=language or None)
    if response_format == "text":
        return PlainTextResponse(r["text"])
    if response_format == "verbose_json":
        return {"text": r["text"], "language": r["language"], "duration": r["sec"], "segments": r["segments"]}
    return {"text": r["text"]}


app.mount("/", StaticFiles(directory=str(config.ROOT / "ui"), html=True), name="ui")
