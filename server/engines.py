"""TTS engines. Each one knows how to describe itself, train, and speak.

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
    tags = []
    rec_min = 10          # minutes of speech recommended for good training
    vram_gb = 8           # rough GPU memory needed for training
    can_train = can_clone = False
    has_base = False      # can speak with the untrained base model, for before/after comparison
    license_note = ""
    train_time = "데이터 양에 따라 다름"
    stages = [["준비", 0, 10], ["학습", 10, 100]]   # label, from %, to % (shown on the training screen)

    def status(self, settings):
        return {"ready": False, "note": "아직 지원하지 않아요"}

    def info(self, settings, gpu_gb=None):
        st = self.status(settings)
        fit = None if gpu_gb is None else gpu_gb + 0.5 >= self.vram_gb
        return {
            "id": self.id, "name": self.name, "desc": self.desc, "tags": self.tags,
            "rec_min": self.rec_min, "vram_gb": self.vram_gb, "fits_gpu": fit,
            "can_train": self.can_train and st["ready"], "can_clone": self.can_clone and st["ready"],
            "ready": st["ready"], "note": st["note"], "license": self.license_note,
            "has_base": self.has_base, "train_time": self.train_time, "stages": self.stages,
            "planned": isinstance(self, Planned),
        }

    def before_train(self):
        """Free GPU memory held by this engine before a training job starts."""

    def train_job(self, model_dir, manifest, params):
        raise NotImplementedError

    def synth(self, model, text, opts, out_path):
        raise NotImplementedError


# ---------------------------------------------------------------- demo
class DemoEngine(Engine):
    id, name = "demo", "데모 엔진"
    desc = "실제 음성을 만들지는 않아요. 데이터 정리부터 학습, 체크포인트, 써보기까지 흐름을 확인하는 용도예요."
    tags = ["설치 필요 없음", "흐름 확인용"]
    rec_min, vram_gb = 1, 0
    can_train = can_clone = has_base = True
    train_time = "약 30초 (데모)"
    stages = [["데이터 준비", 0, 10], ["음색 익히기", 10, 80], ["발음 다듬기", 80, 100]]

    def status(self, settings):
        return {"ready": True, "note": "바로 쓸 수 있어요"}

    def train_job(self, model_dir, manifest, params):
        args = ["-m", "server.workers.demo_train", str(model_dir), str(manifest), str(params.get("epochs", 8))]
        return {"args": args}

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
    can_clone = can_train = has_base = True
    license_note = "MIT"
    train_time = "약 10~40분 (데이터 양에 따라)"
    disk_gb = 3   # checkpoints plus the features GPT-SoVITS extracts while training
    stages = [["데이터 분석", 0, 22], ["음색 익히기 (SoVITS)", 22, 62], ["말투 익히기 (GPT)", 62, 100]]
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
            return {"ready": False, "note": "설정에서 GPT-SoVITS 설치 폴더를 지정해 주세요"}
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
               "STUDIO_LANG": settings.get("language", "ko")}
        base = params.get("base")
        if base:   # continue from another model: its preferred (or last) checkpoint, or imported weights
            start = self._pair(base, {"checkpoint": base.get("preferred"), "checkpoints": base.get("checkpoints")}, root)
            env.update(GSV_START_SOVITS=start["sovits"], GSV_START_GPT=start["gpt"])
        return {"args": ["-m", "server.workers.gsv_train", str(model_dir), str(manifest), str(params.get("epochs", 8))],
                "env": env}


class Planned(Engine):
    def __init__(self, id, name, desc, tags, rec_min, vram_gb, license_note):
        self.id, self.name, self.desc, self.tags = id, name, desc, tags
        self.rec_min, self.vram_gb, self.license_note = rec_min, vram_gb, license_note

    def status(self, settings):
        return {"ready": False, "note": "다음 업데이트에서 연결할 예정이에요"}


ENGINES = {e.id: e for e in [
    GPTSoVITS(),
    Planned("f5_tts", "F5-TTS", "억양이 아주 자연스러워요. 한국어로 쓰려면 데이터가 더 많이 필요해요.",
            ["자연스러운 억양", "데이터 많이 필요"], 60, 10, "코드 MIT · 공식 가중치 CC-BY-NC"),
    Planned("cosyvoice2", "CosyVoice 2", "여러 언어와 감정 표현에 강해요. 그래픽카드 메모리를 많이 써요.",
            ["다국어", "감정 표현"], 30, 16, "Apache-2.0"),
    Planned("xtts", "XTTS v2", "가볍고 설치가 간단해요. 상업적으로 쓰는 건 제한돼요.",
            ["가벼움", "비상업 라이선스"], 10, 8, "CPML (비상업)"),
    DemoEngine(),
]}
