"""Engines. Each one knows how to describe itself, train, and speak (TTS) or listen (STT).

To add a model family, subclass Engine and register it in ENGINES.
"""
import json
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

from . import config


class Engine:
    id = name = desc = ""
    kind = "tts"          # tts: makes speech · stt: writes down speech · llm: chats
    tags = []
    rec_min = 10          # minutes of speech recommended for good training
    vram_gb = 8           # rough GPU memory needed for training
    can_train = can_clone = False
    can_resume = False    # a stopped training can carry on from its last save (the worker reuses its folder)
    has_base = False      # can speak with the untrained base model, for before/after comparison
    license_note = ""
    train_time = "데이터 양에 따라 다름"
    stages = [["준비", 0, 10], ["학습", 10, 100]]   # label, from %, to % (shown on the training screen)
    # Settings the user may change before training (shown under 고급 설정). Each is a dict:
    #   key, group, label, hint, type (int|float|bool), min, max, step,
    #   default (None = the engine decides), auto (what "자동" means, shown when left empty)
    train_options = []
    # Connected through the adapter rules (docs/ENGINES.md): the model files it reads (model_files.CATALOG id)
    # and its own Python environment (envs.SPECS id). Both must be in place before it is ready.
    files = env = None

    def todo(self):
        """What the user still has to get before this engine works: model files, its environment."""
        out = []
        if self.files:
            from . import model_files
            st = model_files.state(self.files)[0]
            if st != "ready":
                spec = model_files.CATALOG[self.files]
                out.append({"what": "files", "id": self.files, "label": "모델 파일 받기", "gb": spec["gb"],
                            "license": spec["license"], "commercial": spec["commercial"], "state": st})
        if self.env:
            from . import envs
            st = envs.state(self.env)
            if st != "ready":
                out.append({"what": "env", "id": self.env, "label": "실행 도구 설치", "gb": envs.SPECS[self.env]["gb"],
                            "state": st})
        return out

    def clean_options(self, raw):
        """Keep only known settings, as the right type and inside their range. Empty means automatic."""
        out = {}
        for o in self.train_options:
            v = (raw or {}).get(o["key"])
            if v is None or v == "":
                v = o.get("default")
                if v is None:
                    continue
            try:
                if o["type"] == "bool":
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "on")
                else:
                    v = (int if o["type"] == "int" else float)(v)
                    v = max(o["min"], min(o["max"], v))
            except (TypeError, ValueError):
                continue
            out[o["key"]] = v
        return out

    def status(self, settings):
        return {"ready": False, "note": "아직 지원하지 않아요"}

    def info(self, settings, gpu_gb=None):
        st = self.status(settings)
        fit = None if gpu_gb is None else gpu_gb + 0.5 >= self.vram_gb
        return {
            "id": self.id, "kind": self.kind, "name": self.name, "desc": self.desc, "tags": self.tags,
            "rec_min": self.rec_min, "vram_gb": self.vram_gb, "fits_gpu": fit,
            "can_train": self.can_train and st["ready"], "can_clone": self.can_clone and st["ready"],
            "ready": st["ready"], "note": st["note"], "license": self.license_note,
            "has_base": self.has_base, "can_resume": self.can_resume, "train_time": self.train_time, "stages": self.stages,
            "planned": isinstance(self, Planned), "options": self.train_options,
            "todo": [] if st["ready"] else self.todo(), "files": self.files, "env": self.env,
        }

    def before_train(self):
        """Free GPU memory held by this engine before a training job starts."""

    def holds_gpu(self):
        """True while a speaking process this app started keeps the model loaded."""
        return False

    def train_job(self, model_dir, manifest, params):
        raise NotImplementedError

    def synth(self, model, text, opts, out_path):
        raise NotImplementedError


def one_on_gpu(keep):
    """Only one speaking model stays loaded: switching models closes the others first (and Whisper's,
    if the data step left it loaded), so a 12GB card never holds three models at once."""
    for e in ENGINES.values():
        if e is not keep and e.holds_gpu():
            e.stop_server()
    from . import stt
    stt.release()


# ---------------------------------------------------------------- demo
class DemoEngine(Engine):
    id, name = "demo", "데모 엔진"
    desc = "실제 음성을 만들지는 않아요. 데이터 정리부터 학습, 체크포인트, 써보기까지 흐름을 확인하는 용도예요."
    tags = ["설치 필요 없음", "흐름 확인용"]
    rec_min, vram_gb = 1, 0
    can_train = can_clone = has_base = can_resume = True
    train_time = "약 30초 (데모)"
    stages = [["데이터 준비", 0, 10], ["음색 익히기", 10, 80], ["발음 다듬기", 80, 100]]
    train_options = [
        dict(key="epochs", group="반복", label="학습 반복 횟수", type="int", min=1, max=100, step=1, default=8,
             hint="데모에서는 숫자만 기록돼요."),
        dict(key="batch", group="메모리", label="한 번에 보는 문장 수 (batch)", type="int", min=1, max=32, step=1,
             default=None, auto="4", hint="데모에서는 숫자만 기록돼요."),
    ]

    def status(self, settings):
        return {"ready": True, "note": "바로 쓸 수 있어요"}

    def train_job(self, model_dir, manifest, params):
        args = ["-m", "server.workers.demo_train", str(model_dir), str(manifest), str(params.get("epochs", 8))]
        return {"args": args, "env": {"STUDIO_TRAIN_OPTS": json.dumps(params.get("options") or {})}}

    def synth(self, model, text, opts, out_path):
        # A babbling tone whose clarity grows with the checkpoint, so comparisons are audible.
        quality = float(opts.get("quality", 1.0))
        speed = float(opts.get("speed", 1.0))
        sr = 24000
        rng = np.random.default_rng(abs(hash(text)) % 2**32)
        parts = []
        for ch in text:
            if ch.isspace() or ch in ",.?!":
                parts.append(np.zeros(int(sr * (0.18 if ch in ",.?!" else 0.06) / speed)))
                continue
            n = int(sr * 0.13 / speed)
            t = np.arange(n) / sr
            f0 = 150 + 40 * np.sin(len(parts) / 3) + rng.uniform(-10, 10)
            voice = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in (1, 2, 3))
            env = np.sin(np.pi * np.arange(n) / n) ** 2
            noise = rng.normal(0, 1, n) * (1 - quality) * 0.8
            parts.append((voice * quality + noise) * env * 0.25)
        y = np.concatenate(parts or [np.zeros(sr // 2)])
        sf.write(str(out_path), y.astype(np.float32), sr)
        return out_path


# ---------------------------------------------------------------- GPT-SoVITS
class GPTSoVITS(Engine):
    id, name = "gpt_sovits", "GPT-SoVITS"
    desc = "적은 데이터로도 목소리를 잘 따라 해요. 처음이라면 이 모델이 무난해요."
    tags = ["한국어", "빠른 복제 가능", "적은 데이터"]
    rec_min, vram_gb = 10, 8
    can_clone = can_train = has_base = can_resume = True
    license_note = "MIT"
    train_time = "약 10~40분 (데이터 양에 따라)"
    disk_gb = 3   # checkpoints plus the features GPT-SoVITS extracts while training
    stages = [["데이터 분석", 0, 22], ["음색 익히기 (SoVITS)", 22, 62], ["말투 익히기 (GPT)", 62, 100]]
    train_options = [
        dict(key="epochs", group="반복", label="음색 학습 반복 (SoVITS)", type="int", min=1, max=50, step=1, default=8,
             hint="목소리 결을 익히는 횟수예요. 늘리면 원래 목소리에 더 가까워지지만, 너무 많으면 소리가 갈라지거나 딱딱해질 수 있어요."),
        dict(key="epochs_gpt", group="반복", label="말투 학습 반복 (GPT)", type="int", min=0, max=100, step=1,
             default=None, auto="음색 반복의 약 2배",
             hint="억양과 말 빠르기를 익히는 횟수예요. 0으로 두면 말투는 기본 모델 그대로 쓰고 학습 시간이 크게 줄어요."),
        dict(key="saves_sovits", group="반복", label="음색 중간 결과 수", type="int", min=1, max=10, step=1,
             default=None, auto="2개",
             hint="학습 도중 몇 번 저장해 둘지예요. 많으면 나중에 더 골라 들을 수 있지만 저장 공간을 더 써요."),
        dict(key="saves_gpt", group="반복", label="말투 중간 결과 수", type="int", min=1, max=10, step=1,
             default=None, auto="3개", hint="말투 학습 도중 저장해 둘 횟수예요."),
        dict(key="batch", group="메모리", label="한 번에 보는 문장 수 (batch)", type="int", min=1, max=32, step=1,
             default=None, auto="그래픽카드에 맞춤",
             hint="크면 빨리 끝나지만 메모리를 많이 써요. ‘메모리가 부족해요’ 오류가 나면 줄여 보세요."),
        dict(key="fp16", group="메모리", label="반정밀도로 학습 (fp16)", type="bool", default=None, auto="켜짐",
             hint="메모리를 아끼고 빨라요. 결과에서 지직거리는 소리가 나면 꺼 보세요."),
        dict(key="lr_sovits", group="학습률", label="음색 학습률", type="float", min=0.00001, max=0.001, step=0.00001,
             default=None, auto="0.0001",
             hint="한 번에 얼마나 크게 고칠지예요. 높이면 빨리 바뀌지만 불안정해질 수 있어요."),
        dict(key="text_low_lr_rate", group="학습률", label="문장 부분 학습률 비율", type="float", min=0.1, max=1.0,
             step=0.05, default=None, auto="0.4", hint="발음 관련 부분은 음색 학습률에 이 비율을 곱해 더 천천히 고쳐요."),
        dict(key="lr_gpt", group="학습률", label="말투 학습률 (최대)", type="float", min=0.001, max=0.05, step=0.001,
             default=None, auto="0.01", hint="말투 학습이 가장 빠를 때의 학습률이에요."),
        dict(key="seed", group="기타", label="난수 시드", type="int", min=0, max=2 ** 31 - 1, step=1,
             default=None, auto="1234", hint="같은 데이터와 설정, 같은 시드면 거의 같은 결과가 나와요. 다른 결과를 보고 싶을 때 바꿔 보세요."),
    ]
    PORT = 9880
    # v2Pro base weights, relative to the GPT-SoVITS folder
    BASE = {"sovits": "GPT_SoVITS/pretrained_models/v2Pro/s2Gv2Pro.pth",
            "gpt": "GPT_SoVITS/pretrained_models/s1v3.ckpt"}
    _proc = None
    _adopted = False
    _lock = threading.Lock()
    _speak_lock = threading.Lock()   # one sentence at a time: loading weights and speaking must not interleave
    _loaded = {}

    @staticmethod
    def _root(settings):
        p = settings["engines"]["gpt_sovits"].get("path") or ""
        return Path(p) if p else None

    def _python(self, settings, root):
        custom = settings["engines"]["gpt_sovits"].get("python")
        if custom:
            return custom
        bundled = root / "runtime" / "python.exe"
        return str(bundled) if bundled.exists() else sys.executable

    def status(self, settings):
        root = self._root(settings)
        if not root:
            return {"ready": False, "note": "모델 다운로드에서 준비하거나, 이미 설치한 폴더를 연결해 주세요"}
        if not (root / "api_v2.py").exists():
            return {"ready": False, "note": "지정한 폴더에서 api_v2.py를 찾지 못했어요"}
        missing = [p for p in self.BASE.values() if not (root / p).exists()]
        if missing:
            return {"ready": False, "note": "v2Pro 기본 모델 파일이 없어요: " + ", ".join(Path(m).name for m in missing)}
        return {"ready": True, "note": "빠른 복제와 학습 모두 가능"}

    def _get(self, path, params, timeout=300):
        url = f"http://127.0.0.1:{self.PORT}{path}?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read()

    def _infer_config(self, root):
        """Our own copy of tts_infer.yaml, so the user's GPT-SoVITS settings are never rewritten."""
        path = config.HOME / "engines" / "gpt_sovits_infer.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(
                "custom:\n"
                "  bert_base_path: GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large\n"
                "  cnhuhbert_base_path: GPT_SoVITS/pretrained_models/chinese-hubert-base\n"
                "  device: cuda\n  is_half: true\n"
                f"  t2s_weights_path: {self.BASE['gpt']}\n  version: v2Pro\n"
                f"  vits_weights_path: {self.BASE['sovits']}\n",
                encoding="utf-8",
            )
        return path

    def _alive(self):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.PORT}/docs", timeout=1)
            return True
        except Exception:
            return False

    def _leftover(self):
        """A speaking server an earlier run of this app started and left behind (it runs with our config)."""
        mark = str(config.HOME / "engines" / "gpt_sovits_infer.yaml")
        try:
            import psutil
            for c in psutil.net_connections("tcp"):
                if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == self.PORT and c.pid:
                    p = psutil.Process(c.pid)
                    if mark in p.cmdline():
                        return p
        except Exception:
            pass
        return None

    def stop_server(self):
        with self._lock:
            if self._proc and self._proc.poll() is None:
                self._proc.kill()
                self._proc.wait()
            elif (old := self._leftover()) is not None:   # frees its GPU memory before training
                try:
                    old.kill()
                    old.wait(10)
                except Exception:
                    pass
            GPTSoVITS._proc, GPTSoVITS._loaded, GPTSoVITS._adopted = None, {}, False

    before_train = stop_server

    def holds_gpu(self):
        return bool(GPTSoVITS._proc and GPTSoVITS._proc.poll() is None)

    def _ensure_server(self, settings):
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return
            if self._alive():   # already running (left from before, or started by hand): use it
                if not GPTSoVITS._adopted:
                    GPTSoVITS._adopted, GPTSoVITS._loaded = True, {}
                return
            GPTSoVITS._adopted = False
            root = self._root(settings)
            GPTSoVITS._proc = subprocess.Popen(
                [self._python(settings, root), "api_v2.py", "-a", "127.0.0.1", "-p", str(self.PORT),
                 "-c", str(self._infer_config(root))],
                cwd=str(root), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            GPTSoVITS._loaded = {}
            for _ in range(240):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{self.PORT}/docs", timeout=1)
                    return
                except Exception:
                    if self._proc.poll() is not None:
                        raise RuntimeError("GPT-SoVITS 서버가 바로 종료됐어요. 설치 폴더를 확인해 주세요.")
                    time.sleep(0.5)
            raise RuntimeError("GPT-SoVITS 서버가 2분 안에 켜지지 않았어요.")

    def _pair(self, model, opts, root):
        """Which SoVITS + GPT weights to speak with."""
        pair = {k: str(root / v) for k, v in self.BASE.items()}
        want = opts.get("checkpoint")
        if want == "base":
            return pair
        for w in model.get("weights", []):  # imported weights override the base
            pair["gpt" if w["role"] == "gpt" else "sovits"] = w["path"]
        cks = opts.get("checkpoints") or []
        ck = next((c for c in cks if c["name"] == want), cks[-1] if cks else None)
        if ck:
            try:
                pair.update(json.loads(Path(ck["path"]).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        return pair

    def synth(self, model, text, opts, out_path):
        settings = config.load_settings()
        root = self._root(settings)
        GPTSoVITS.PORT = int(settings["engines"]["gpt_sovits"].get("port") or 9880)
        ref = model.get("ref") or {}
        if not ref.get("path"):
            raise RuntimeError("참고할 목소리 문장이 없어요. 데이터를 골라 주세요.")
        lang = settings.get("language", "ko")
        # the server holds one pair of weights at a time; without the lock, a sentence asked for
        # while another checkpoint is loading (e.g. during the automatic check) is read in the wrong voice
        if not self.holds_gpu():
            one_on_gpu(self)
        with self._speak_lock:
            self._ensure_server(settings)
            for role, path in self._pair(model, opts, root).items():
                key = "set_gpt_weights" if role == "gpt" else "set_sovits_weights"
                if self._loaded.get(key) != path:
                    self._get("/" + key, {"weights_path": path})
                    self._loaded[key] = path
            audio = self._get("/tts", {
                "text": text, "text_lang": lang, "ref_audio_path": ref["path"],
                "prompt_text": ref.get("text", ""), "prompt_lang": lang,
                "speed_factor": opts.get("speed", 1.0), "media_type": "wav",
            })
        Path(out_path).write_bytes(audio)
        return out_path

    def train_job(self, model_dir, manifest, params):
        settings = config.load_settings()
        root = self._root(settings)
        env = {"GSV_ROOT": str(root), "GSV_PYTHON": self._python(settings, root),
               "STUDIO_LANG": settings.get("language", "ko"),
               "STUDIO_TRAIN_OPTS": json.dumps(params.get("options") or {})}
        base = params.get("base")
        if base:   # continue from another model: its preferred (or last) checkpoint, or imported weights
            start = self._pair(base, {"checkpoint": base.get("preferred"), "checkpoints": base.get("checkpoints")}, root)
            env.update(GSV_START_SOVITS=start["sovits"], GSV_START_GPT=start["gpt"])
        return {"args": ["-m", "server.workers.gsv_train", str(model_dir), str(manifest), str(params.get("epochs", 8))],
                "env": env}


# ---------------------------------------------------------------- Whisper (STT)
def missing_packages():
    """Training tools the studio's own Python still needs for Whisper fine-tuning."""
    import importlib
    import importlib.util
    importlib.invalidate_caches()   # installed while the app runs
    return [n for n in ("transformers", "peft") if importlib.util.find_spec(n) is None]


class Whisper(Engine):
    id, kind, name = "whisper", "stt", "Whisper"
    desc = "OpenAI의 받아쓰기 모델(large-v3-turbo)에 내 목소리, 말버릇, 자주 쓰는 단어를 더 가르쳐요."
    tags = ["한국어", "LoRA", "데이터 정리에도 써요"]
    rec_min, vram_gb = 10, 6
    can_train = can_resume = True
    license_note = "MIT"
    train_time = "약 5~20분 (데이터 양에 따라)"
    disk_gb = 4   # the merged model and its converted copy, plus a small file per epoch
    base_model = "openai/whisper-large-v3-turbo"
    stages = [["준비", 0, 10], ["내 말 익히기", 10, 95], ["받아쓰기용으로 바꾸기", 95, 100]]
    train_options = [
        dict(key="epochs", group="반복", label="학습 반복 횟수", type="int", min=1, max=30, step=1, default=5,
             hint="문장 전체를 몇 번 볼지예요. 많을수록 내 말에 더 맞춰지지만, 너무 많으면 다른 사람 말이나 새 문장을 오히려 못 알아들을 수 있어요."),
        dict(key="batch", group="메모리", label="한 번에 보는 문장 수 (batch)", type="int", min=1, max=32, step=1,
             default=None, auto="그래픽카드에 맞춤",
             hint="메모리가 부족하다는 오류가 나면 줄여 주세요."),
        dict(key="lr", group="세부", label="학습률", type="float", min=0.000005, max=0.001, step=0.00001,
             default=None, auto="0.0001", hint="한 번에 얼마나 크게 고칠지예요. 크면 빨리 배우지만 원래 실력을 잃기 쉬워요."),
        dict(key="lora_rank", group="세부", label="LoRA rank", type="int", min=4, max=64, step=4, default=None, auto="16",
             hint="새로 배우는 부분의 크기예요. 크면 더 많이 배울 수 있지만 중간 결과 파일이 커져요."),
        dict(key="seed", group="세부", label="난수 시드", type="int", min=0, max=999999, step=1, default=None, auto="1234",
             hint="같은 값이면 시험 문장과 학습 순서가 같아져서 결과를 비교하기 쉬워요."),
    ]

    def status(self, settings):
        miss = missing_packages()
        if miss:
            return {"ready": False, "note": f"학습 도구({', '.join(miss)})를 설치해야 해요"}
        return {"ready": True, "note": "바로 학습할 수 있어요"}

    def train_job(self, model_dir, manifest, params):
        s = config.load_settings()
        return {"args": ["-m", "server.workers.stt_train", str(model_dir), str(manifest)],
                "env": {"STUDIO_TRAIN_OPTS": json.dumps(params.get("options") or {}),
                        "STUDIO_STT_BASE": self.base_model, "STUDIO_LANG": s.get("language") or ""}}


# ---------------------------------------------------------------- models that run in their own environment
class ServedEngine(Engine):
    """An engine connected through the adapter rules (docs/ENGINES.md): its files (model_files), its own
    Python (envs), and one process there that keeps the model loaded and speaks on request
    (protocol: workers/serve_loop.py). Subclasses set files/env, serve_module and files_env."""
    serve_module = ""
    files_env = ""          # env var that tells the worker where the downloaded files are
    can_clone = has_base = True

    def __init__(self):
        self._proc, self._cpu, self._seq = None, False, 0
        self._lock = threading.Lock()

    def status(self, settings):
        todo = self.todo()
        if not todo:
            return {"ready": True, "note": "빠른 복제와 학습 모두 가능" if self.can_train else "빠른 복제로 바로 쓸 수 있어요"}
        return {"ready": False, "note": "먼저 준비해야 해요 (" + " · ".join(t["label"] for t in todo) + ")"}

    def _env(self):
        from . import model_files
        return {self.files_env: str(model_files.folder(self.files))}

    def stop_server(self):
        with self._lock:
            p, self._proc = self._proc, None
            if p and p.poll() is None:
                try:
                    p.stdin.close()
                    p.wait(5)
                except Exception:
                    p.kill()

    before_train = stop_server

    def holds_gpu(self):
        return bool(self._proc and self._proc.poll() is None)

    def _start(self, cpu):
        import os
        import queue
        from . import envs
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", **self._env())
        if cpu:
            env["CUDA_VISIBLE_DEVICES"] = ""   # a training job has the GPU
        p = subprocess.Popen([str(envs.python(self.env)), "-u", "-m", self.serve_module], cwd=str(config.ROOT),
                             env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        p.answers, p.log = queue.Queue(), []

        def read():
            for line in p.stdout:
                if line.startswith("@@"):
                    try:
                        p.answers.put(json.loads(line[2:]))
                        continue
                    except ValueError:
                        pass
                p.log = (p.log + [line.rstrip()])[-40:]
            p.answers.put(None)
        threading.Thread(target=read, daemon=True).start()
        self._proc, self._cpu = p, cpu
        self._answer(p, 0, 300, f"{self.name}을(를) 불러오지 못했어요")

    @staticmethod
    def _answer(p, want, timeout, what):
        import queue
        end = time.time() + timeout
        while True:
            try:
                a = p.answers.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                raise RuntimeError(f"{what}: 시간이 너무 오래 걸려요")
            if a is None:
                tail = "\n".join(p.log[-5:])
                raise RuntimeError(f"{what}. 자세한 기록: {tail}")
            if a.get("id") == want:
                if not a.get("ok"):
                    raise RuntimeError(a.get("error") or what)
                return a

    def _ckpt(self, model, opts):
        """Trained weights to speak with, or None for the base model. Engines that train override it."""
        return None

    def synth(self, model, text, opts, out_path):
        from .jobs import manager
        ref = model.get("ref") or {}
        if not ref.get("path"):
            raise RuntimeError("참고할 목소리 문장이 없어요. 데이터를 골라 주세요.")
        st = self.status(None)
        if not st["ready"]:
            raise RuntimeError(st["note"])
        cpu = manager.busy_gpu()
        if not self.holds_gpu():   # about to load: the model used before leaves the GPU first
            one_on_gpu(self)
        with self._lock:
            p = self._proc
            if p and (p.poll() is not None or (self._cpu and not cpu)):   # died, or the GPU is free again
                try:
                    p.kill()
                except Exception:
                    pass
                p = self._proc = None
            if not p:
                self._start(cpu)
                p = self._proc
            self._seq += 1
            req = {"id": self._seq, "text": text, "lang": config.load_settings().get("language") or "ko",
                   "ref": [ref["path"]], "ref_text": ref.get("text", ""), "ckpt": self._ckpt(model, opts),
                   "out": str(out_path), "speed": opts.get("speed", 1.0)}
            p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
            p.stdin.flush()
            self._answer(p, req["id"], 600, "문장을 읽지 못했어요")
        return out_path


class XTTS(ServedEngine):
    id, name = "xtts", "XTTS v2"
    desc = "참고 문장 몇 초로 바로 따라 하고, 내 녹음으로 학습하면 더 닮아져요. 상업적으로 쓰는 건 제한돼요."
    tags = ["한국어", "빠른 복제", "학습 가능", "비상업"]
    files = env = "xtts"
    serve_module, files_env = "server.workers.xtts_serve", "XTTS_FILES"
    rec_min, vram_gb = 10, 10
    disk_gb = 3   # a few checkpoints of the GPT part (~0.8GB each)
    can_train = can_resume = True
    license_note = "코드 MPL-2.0 · 가중치 CPML (비상업)"
    train_time = "약 10~30분 (데이터 양에 따라)"
    stages = [["준비", 0, 8], ["말투와 음색 익히기", 8, 100]]
    train_options = [
        dict(key="epochs", group="반복", label="학습 반복 횟수", type="int", min=1, max=40, step=1, default=6,
             hint="문장 전체를 몇 번 볼지예요. 늘리면 내 목소리에 더 가까워지지만, 너무 많으면 발음이 뭉개지거나 같은 말을 되풀이할 수 있어요."),
        dict(key="saves", group="반복", label="중간 결과 수", type="int", min=1, max=10, step=1, default=None, auto="3개",
             hint="학습 도중 몇 번 저장해 둘지예요. 하나에 0.8GB 정도예요."),
        dict(key="batch", group="메모리", label="한 번에 보는 문장 수 (batch)", type="int", min=1, max=8, step=1,
             default=None, auto="그래픽카드에 맞춤", hint="‘메모리가 부족해요’ 오류가 나면 1로 줄여 보세요."),
        dict(key="lr", group="세부", label="학습률", type="float", min=0.000001, max=0.00005, step=0.000001,
             default=None, auto="0.000005", hint="한 번에 얼마나 크게 고칠지예요. 높이면 빨리 닮아지지만 원래 발음 실력을 잃기 쉬워요."),
        dict(key="seed", group="세부", label="난수 시드", type="int", min=0, max=999999, step=1, default=None, auto="1234",
             hint="같은 값이면 시험 문장과 학습 순서가 같아져서 결과를 비교하기 쉬워요."),
    ]

    def train_job(self, model_dir, manifest, params):
        from . import envs
        s = config.load_settings()
        env = {**self._env(), "STUDIO_LANG": s.get("language") or "ko",
               "STUDIO_TRAIN_OPTS": json.dumps(params.get("options") or {})}
        base = params.get("base")
        if base and base.get("engine") == self.id:   # continue from another XTTS model
            start = self._ckpt(base, {"checkpoint": base.get("preferred"), "checkpoints": base.get("checkpoints")})
            if start:
                env["XTTS_START"] = start
        return {"args": ["-m", "server.workers.xtts_train", str(model_dir), str(manifest)],
                "python": str(envs.python(self.env)), "env": env}

    def _ckpt(self, model, opts):
        want = opts.get("checkpoint")
        if want == "base":
            return None
        cks = opts.get("checkpoints") or []
        ck = next((c for c in cks if c["name"] == want), cks[-1] if cks else None)
        return ck["path"] if ck else None


class F5TTS(ServedEngine):
    id, name = "f5_tts", "F5-TTS"
    desc = "참고 문장 하나로 억양까지 자연스럽게 따라 해요. 영어와 중국어로 배운 모델이라 한국어는 서툴러요."
    tags = ["영어·중국어", "빠른 복제", "비상업"]
    files = env = "f5_tts"
    serve_module, files_env = "server.workers.f5_serve", "F5_FILES"
    rec_min, vram_gb = 1, 6
    license_note = "코드 MIT · 가중치 CC-BY-NC (비상업)"


class CosyVoice2(ServedEngine):
    id, name = "cosyvoice2", "CosyVoice 2"
    desc = "한국어를 포함한 여러 언어와 감정 표현에 강해요. 참고 문장 하나로 바로 따라 해요. 상업적으로도 쓸 수 있어요."
    tags = ["한국어", "다국어", "빠른 복제", "상업 이용 가능"]
    files = env = "cosyvoice2"
    serve_module, files_env = "server.workers.cosyvoice_serve", "COSY_FILES"
    rec_min, vram_gb = 1, 8
    license_note = "Apache-2.0"


# ---------------------------------------------------------------- LLMs
class LLM(ServedEngine):
    """A chat model the user teaches with their conversations or question-answer sheets (QLoRA).
    All of them share one environment ("llm"); each has its own downloaded weights."""
    kind = "llm"
    env = "llm"
    serve_module, files_env = "server.workers.llm_serve", "LLM_FILES"
    can_train = can_resume = has_base = True
    can_clone = False
    rec_min = 0
    disk_gb = 2     # LoRA adapters: tens to a few hundred MB each
    train_time = "대화 수와 모델 크기에 따라 수 분~수 시간"
    stages = [["준비", 0, 8], ["말투와 답변 익히기", 8, 97], ["정리", 97, 100]]
    train_options = [
        dict(key="epochs", group="반복", label="학습 반복 횟수", type="int", min=1, max=20, step=1, default=None,
             auto="대화 수에 맞춤 (3~6회)", hint="대화 전체를 몇 번 볼지예요. 늘리면 말투가 더 닮지만, 너무 많으면 학습한 문장만 되풀이해요."),
        dict(key="saves", group="반복", label="중간 결과 수", type="int", min=1, max=20, step=1, default=None, auto="매회",
             hint="학습 도중 몇 번 저장해 둘지예요. 하나에 수십~수백 MB예요."),
        dict(key="max_len", group="메모리", label="한 번에 읽는 길이 (토큰)", type="int", min=256, max=4096, step=128,
             default=None, auto="1024 (큰 모델은 768)", hint="이보다 긴 대화는 앞부분을 잘라요. 줄이면 메모리를 덜 써요."),
        dict(key="batch", group="메모리", label="한 번에 보는 대화 수 (batch)", type="int", min=1, max=8, step=1,
             default=None, auto="그래픽카드에 맞춤", hint="‘메모리가 부족해요’ 오류가 나면 1로 줄여 보세요."),
        dict(key="lr", group="세부", label="학습률", type="float", min=0.00001, max=0.001, step=0.00001,
             default=None, auto="0.0002", hint="한 번에 얼마나 크게 고칠지예요. 높이면 빨리 닮지만 원래 실력을 잃기 쉬워요."),
        dict(key="lora_rank", group="세부", label="LoRA rank", type="int", min=4, max=128, step=4, default=None, auto="16",
             hint="새로 배우는 부분의 크기예요. 키우면 더 많이 배우지만 파일이 커지고 학습한 문장을 외우기 쉬워요."),
        dict(key="seed", group="세부", label="난수 시드", type="int", min=0, max=999999, step=1, default=None, auto="1234",
             hint="같은 값이면 시험 대화와 학습 순서가 같아져서 결과를 비교하기 쉬워요."),
    ]

    def __init__(self, id, name, desc, tags, vram_gb, license_note, custom=None):
        super().__init__()
        self.id, self.name, self.desc, self.tags = id, name, desc, tags
        self.files, self.vram_gb, self.license_note = id, vram_gb, license_note
        self.custom = custom        # a model the user added (server/llm_bases.py), or None
        self.local = custom["path"] if custom and custom["source"] == "folder" else None
        if self.local:
            self.files = None       # used where it is: nothing to download

    def status(self, settings):
        if self.local and not (Path(self.local) / "config.json").is_file():
            return {"ready": False, "note": f"모델 폴더를 찾지 못했어요 ({self.local}). 옮겼다면 목록에서 빼고 다시 추가해 주세요."}
        todo = self.todo()
        if not todo:
            return {"ready": True, "note": "학습과 대화 모두 가능"}
        return {"ready": False, "note": "먼저 준비해야 해요 (" + " · ".join(t["label"] for t in todo) + ")"}

    def _env(self):
        return {self.files_env: self.local} if self.local else super()._env()

    def base_gb(self):
        """Size of the base model's files (the GGUF export needs room for a merged copy)."""
        from . import model_files
        return self.custom["gb"] if self.local else model_files.CATALOG[self.files]["gb"]

    def info(self, settings, gpu_gb=None):
        c = self.custom
        return {**super().info(settings, gpu_gb), "base_gb": self.base_gb(),
                "custom": c and {k: c.get(k) for k in ("source", "path", "repo", "url", "arch", "params_b", "gb")}}

    def train_job(self, model_dir, manifest, params):
        from . import envs
        return {"args": ["-m", "server.workers.llm_train", str(model_dir), str(manifest)],
                "python": str(envs.python(self.env)),
                "env": {**self._env(), "LLM_SYSTEM": params.get("system") or "",
                        "STUDIO_TRAIN_OPTS": json.dumps(params.get("options") or {})}}

    def _ckpt(self, model, opts):
        """The LoRA adapter folder to answer with, or None for the base model."""
        want = opts.get("checkpoint")
        if want == "base":
            return None
        cks = model.get("checkpoints") or []
        want = want or model.get("preferred")
        ck = next((c for c in cks if c["name"] == want), cks[-1] if cks else None)
        if not ck:
            return None
        try:
            return json.loads(Path(ck["path"]).read_text(encoding="utf-8"))["adapter"]
        except (OSError, ValueError, KeyError):
            return None

    def chat(self, model, messages, opts):
        """Yields {"delta": text} while the answer is written, then {"done": True, "text", "tokens", "took", "device"}."""
        import queue
        from .jobs import manager
        st = self.status(None)
        if not st["ready"]:
            raise RuntimeError(st["note"])
        cpu = manager.busy_gpu()
        if not self.holds_gpu():
            one_on_gpu(self)
        with self._lock:
            p = self._proc
            if p and (p.poll() is not None or (self._cpu and not cpu)):
                try:
                    p.kill()
                except Exception:
                    pass
                p = self._proc = None
            if not p:
                self._start(cpu)
                p = self._proc
            self._seq += 1
            rid = self._seq
            req = {"id": rid, "messages": messages, "system": opts.get("system", model.get("system") or ""),
                   "adapter": self._ckpt(model, opts), "max_new_tokens": int(opts.get("max_new_tokens") or 400),
                   "temperature": float(opts.get("temperature", 0.7))}
            p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
            p.stdin.flush()
            end = time.time() + 600
            while True:
                try:
                    a = p.answers.get(timeout=max(0.1, end - time.time()))
                except queue.Empty:
                    raise RuntimeError("답변이 너무 오래 걸려요")
                if a is None:
                    raise RuntimeError("대화 모델이 멈췄어요. 자세한 기록: " + "\n".join(p.log[-5:]))
                if a.get("id") != rid:
                    continue   # what was left of an answer nobody waited for
                if "delta" in a:
                    yield {"delta": a["delta"]}
                elif a.get("ok"):
                    yield {"done": True, **{k: a.get(k) for k in ("text", "tokens", "took", "device")}}
                    return
                else:
                    raise RuntimeError(a.get("error") or "답변하지 못했어요")


LLMS = [
    LLM("qwen3_4b", "Qwen3 4B", "말투와 업무 답변 모두 무난해요. 처음이라면 이 모델을 추천해요.",
        ["추천", "한국어", "상업 이용 가능"], 8, "Apache-2.0 (상업 이용 가능)"),
    LLM("qwen3_1_7b", "Qwen3 1.7B", "가볍고 빨라요. 말투를 익히는 데는 충분하고 학습도 금방 끝나요.",
        ["가벼움", "한국어", "상업 이용 가능"], 6, "Apache-2.0 (상업 이용 가능)"),
    LLM("qwen3_8b", "Qwen3 8B", "더 똑똑하지만 학습이 오래 걸리고 그래픽카드 메모리를 많이 써요.",
        ["똑똑함", "한국어", "상업 이용 가능"], 11, "Apache-2.0 (상업 이용 가능)"),
    LLM("gemma3_4b", "Gemma 3 4B", "한국어 문장이 자연스러운 편이에요. Gemma 이용 약관을 따라야 해요.",
        ["한국어", "자연스러운 문장", "Gemma 약관"], 9, "Gemma 이용 약관 (상업 이용 가능, 금지된 사용 정책 준수)"),
    LLM("gemma3_12b", "Gemma 3 12B", "가장 크고 똑똑하지만 12GB 그래픽카드에서는 빠듯하고 학습이 오래 걸려요.",
        ["똑똑함", "한국어", "Gemma 약관"], 13, "Gemma 이용 약관 (상업 이용 가능, 금지된 사용 정책 준수)"),
]


def custom_llm(c):
    """One model the user added (server/llm_bases.py) as an LLM like the built-in ones."""
    where = "내 PC의 폴더" if c["source"] == "folder" else "Hugging Face"
    lic = c.get("license") or "직접 확인해 주세요"
    return LLM(c["id"], c["name"], f"직접 추가한 {c['arch']} 모델이에요 (약 {c['params_b']:.1f}B, {where}).",
               ["직접 추가", c["arch"]], c["vram_gb"], lic, custom=c)


def load_custom_llms():
    """Bring ENGINES in line with the user's list of added models (after adding or removing one)."""
    from . import llm_bases
    want = {c["id"]: c for c in llm_bases.entries()}
    for eid in [k for k, e in ENGINES.items() if getattr(e, "custom", None) and k not in want]:
        ENGINES.pop(eid).stop_server()
    for eid, c in want.items():
        if eid not in ENGINES:
            ENGINES[eid] = custom_llm(c)


class Planned(Engine):
    def __init__(self, id, name, desc, tags, rec_min, vram_gb, license_note):
        self.id, self.name, self.desc, self.tags = id, name, desc, tags
        self.rec_min, self.vram_gb, self.license_note = rec_min, vram_gb, license_note

    def status(self, settings):
        from . import model_files
        if self.id in model_files.CATALOG and model_files.state(self.id)[0] == "ready":
            return {"ready": False, "note": "모델 파일은 받아 뒀어요. 학습과 말하기는 다음 업데이트에서 연결해요"}
        return {"ready": False, "note": "다음 업데이트에서 연결할 예정이에요"}


ENGINES = {e.id: e for e in [
    GPTSoVITS(),
    XTTS(),
    CosyVoice2(),
    F5TTS(),
    DemoEngine(),
    Whisper(),
    *LLMS,
]}
load_custom_llms()
