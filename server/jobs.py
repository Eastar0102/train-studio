"""Background jobs: each job is a worker subprocess. GPU work (training, preparing, checking) runs one at a
time because it shares the GPU; downloads and installs run in a second lane so they never hold that up.

Workers talk to us on stdout. A line starting with "@@" is a JSON event:
  @@{"type": "progress", "pct": 42.0, "stage": "음색 익히기"}
  @@{"type": "checkpoint", "name": "50%", "pct": 50, "path": "..."}
  @@{"type": "result", "data": {...}}
  @@{"type": "info", "data": {...}}                    settings the worker chose (shown in the report)
  @@{"type": "metric", "x": 120, "values": {"gpt_loss": 1.2}}   a point on each named curve
Every other line is kept as the job's log.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections import deque

import psutil

from . import config
from .store import new_id, write_json, read_json

PY = sys.executable


def keep_awake(on):
    """Stop Windows from going to sleep while a job runs (a sleeping PC pauses a long training).
    Applies to the calling thread: the job runner thread, which lives as long as the app."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
    except Exception:
        pass


class Job:
    def __init__(self, kind, title, cmd, cwd=None, env=None, meta=None, on_done=None, before=None):
        self.id = new_id("job-")
        self.kind, self.title, self.cmd = kind, title, cmd
        self.cwd, self.env, self.meta = cwd, env, meta or {}
        self.on_done, self.before = on_done, before
        self.status = "queued"  # queued running paused done failed canceled
        self.pct, self.stage = 0.0, "대기 중"
        self.checkpoints, self.result, self.error = [], None, None
        self.created, self.started, self.ended = time.time(), None, None
        self.paused_total, self._paused_at = 0.0, None
        self.log = deque(maxlen=400)
        self.proc = None
        self.info, self.metrics, self.latest = {}, {}, {}   # metrics: name -> [[x, y], ...]
        self.stage_times = []                               # [[stage, started_at], ...]
        self.gpu = {"peak_mb": 0, "util_sum": 0, "samples": 0, "total_mb": 0}

    MAX_POINTS = 600

    def add_metric(self, x, values):
        for k, v in values.items():
            if v is None:
                continue
            pts = self.metrics.setdefault(k, [])
            pts.append([x, v])
            if len(pts) > self.MAX_POINTS:  # keep the whole curve, at half the resolution
                self.metrics[k] = pts[::2]
            self.latest[k] = v

    def gpu_summary(self):
        g = self.gpu
        if not g["samples"]:
            return None
        return {"peak_gb": round(g["peak_mb"] / 1024, 1), "total_gb": round(g["total_mb"] / 1024, 1),
                "avg_util": round(g["util_sum"] / g["samples"])}

    def eta_sec(self):
        if self.status != "running" or not self.started or self.pct < 2:
            return None
        spent = time.time() - self.started - self.paused_total
        return max(0, spent / self.pct * (100 - self.pct))

    def public(self):
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "status": self.status,
            "pct": round(self.pct, 1), "stage": self.stage, "eta_sec": self.eta_sec(),
            "checkpoints": self.checkpoints, "result": self.result, "error": self.error,
            "meta": self.meta, "created": self.created, "started": self.started, "ended": self.ended,
            "log_tail": list(self.log)[-30:],
            "info": self.info, "metrics": self.metrics, "latest": self.latest,
            "stage_times": self.stage_times, "gpu": self.gpu_summary(),
        }

    def save(self):
        try:
            write_json(config.JOBS / f"{self.id}.json", self.public())
        except OSError as e:  # a status file must never take the job down
            self.log.append(f"[save error] {e}")


NET_KINDS = {"download", "setup", "install"}   # only need the internet and the disk


class JobManager:
    def __init__(self):
        self.jobs = {}
        self.queues = {"gpu": deque(), "net": deque()}
        self.cv = threading.Condition()
        for lane in self.queues:
            threading.Thread(target=self._loop, args=(lane,), daemon=True).start()

    @staticmethod
    def lane(job):
        return "net" if job.kind in NET_KINDS else "gpu"

    # ---- public API ----
    def submit(self, kind, title, args, meta=None, on_done=None, cwd=None, env=None, python=None, before=None):
        """before: called right before the worker starts (not at submit time: jobs ahead may still need things)."""
        cmd = [python or PY, "-u"] + args
        job = Job(kind, title, cmd, cwd=cwd or str(config.ROOT), env=env, meta=meta, on_done=on_done, before=before)
        with self.cv:
            self.jobs[job.id] = job
            self.queues[self.lane(job)].append(job)
            self.cv.notify_all()
        job.save()
        return job

    def get(self, job_id):
        job = self.jobs.get(job_id)
        return job.public() if job else read_json(config.JOBS / f"{job_id}.json")

    def list(self):
        return [j.public() for j in sorted(self.jobs.values(), key=lambda j: -j.created)]

    def pause(self, job_id):
        job = self.jobs.get(job_id)
        if job and job.status == "running" and job.proc:
            for p in self._tree(job.proc.pid):
                p.suspend()
            job.status, job._paused_at = "paused", time.time()
            job.save()
        return job and job.public()

    def resume(self, job_id):
        job = self.jobs.get(job_id)
        if job and job.status == "paused" and job.proc:
            for p in self._tree(job.proc.pid):
                p.resume()
            job.paused_total += time.time() - (job._paused_at or time.time())
            job.status = "running"
            job.save()
        return job and job.public()

    def cancel(self, job_id):
        job = self.jobs.get(job_id)
        if not job:
            return None
        with self.cv:
            q = self.queues[self.lane(job)]
            if job in q:
                q.remove(job)
                job.status, job.ended = "canceled", time.time()
                queued = True
            else:
                queued = False
        if queued:   # never started: its owner still has to hear (a model would stay ‘training’)
            if job.on_done:
                try:
                    job.on_done(job)
                except Exception as e:
                    job.log.append(f"[on_done error] {e}")
            job.save()
            return job.public()
        if job.status == "running" and not job.proc:   # still in before(): _run sees this and does not start it
            job.status = "canceled"
            job.save()
            return job.public()
        if job.proc and job.status in ("running", "paused"):
            job.status = "canceled"
            for p in reversed(self._tree(job.proc.pid)):
                try:
                    p.resume()
                    p.kill()
                except psutil.Error:
                    pass
        return job.public()

    def shutdown(self):
        """App is closing: drop what is queued and stop what runs, so no worker keeps the GPU."""
        with self.cv:
            for q in self.queues.values():
                for job in list(q):
                    job.status, job.error = "canceled", "앱이 꺼져서 멈췄습니다."
                    job.save()
                q.clear()
        for job in list(self.jobs.values()):
            if job.proc and job.status in ("running", "paused"):
                job.error = "앱이 꺼져서 멈췄습니다."
                self.cancel(job.id)

    @staticmethod
    def recover():
        """Job files a previous run left mid-flight (the app closed): they did not finish."""
        for p in config.JOBS.glob("*.json"):
            j = read_json(p)
            if j and j.get("status") in ("queued", "running", "paused"):
                j.update(status="failed", error="앱이 꺼져서 멈췄습니다.", eta_sec=None)
                write_json(p, j)

    def active(self):
        """Jobs queued or running, newest first (to warn before the app is closed)."""
        return [j for j in self.jobs.values() if j.status in ("queued", "running", "paused")]

    def busy_gpu(self):
        return any(j.status in ("running", "paused") and self.lane(j) == "gpu" for j in self.jobs.values())

    # ---- internals ----
    @staticmethod
    def _tree(pid):
        try:
            root = psutil.Process(pid)
            return [root] + root.children(recursive=True)
        except psutil.Error:
            return []

    def _loop(self, lane):
        queue = self.queues[lane]
        while True:
            with self.cv:
                while not queue:
                    self.cv.wait()
                job = queue.popleft()
            keep_awake(True)
            try:
                self._run(job)
            except Exception as e:  # keep the runner alive for the next job
                job.status, job.error = "failed", f"작업 관리 중 문제가 생겼습니다: {e}"
                job.save()
            with self.cv:
                if not queue:   # the setting belongs to this lane's thread; the other lane keeps its own
                    keep_awake(False)

    def _run(self, job):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", **(job.env or {}))
        log_file = open(config.JOBS / f"{job.id}.log", "a", encoding="utf-8")
        job.status, job.started, job.stage = "running", time.time(), "시작하는 중"
        job.save()
        if job.kind == "train":
            threading.Thread(target=self._sample_gpu, args=(job,), daemon=True).start()
        try:
            if job.before:
                job.before()
            if job.status == "canceled":   # canceled while getting ready
                return
            job.proc = subprocess.Popen(
                job.cmd, cwd=job.cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            last_save = 0
            for line in job.proc.stdout:
                line = line.rstrip("\n")
                if line.startswith("@@"):
                    self._event(job, line[2:])
                else:
                    job.log.append(line)
                    log_file.write(line + "\n")
                if time.time() - last_save > 1:
                    job.save()
                    last_save = time.time()
            code = job.proc.wait()
            if job.status == "canceled":
                pass
            elif code == 0:
                job.status, job.pct, job.stage = "done", 100.0, "완료"
            else:
                job.status = "failed"
                job.error = job.error or self._explain(job)
        except Exception as e:  # worker could not even start
            job.status, job.error = "failed", f"작업을 시작하지 못했습니다: {e}"
        finally:
            log_file.close()
            job.ended = time.time()
            if job.on_done:
                try:
                    job.on_done(job)
                except Exception as e:
                    job.log.append(f"[on_done error] {e}")
            job.save()

    @staticmethod
    def _event(job, raw):
        try:
            ev = json.loads(raw)
        except ValueError:
            job.log.append("@@" + raw)
            return
        t = ev.get("type")
        if t == "progress":
            job.pct = float(ev.get("pct", job.pct))
            job.stage = ev.get("stage", job.stage)
            if not job.stage_times or job.stage_times[-1][0] != job.stage:
                job.stage_times.append([job.stage, time.time()])
        elif t == "metric":
            job.add_metric(ev.get("x", 0), ev.get("values") or {})
        elif t == "info":
            job.info.update(ev.get("data") or {})
        elif t == "checkpoint":
            job.checkpoints.append({k: ev[k] for k in ("name", "pct", "path") if k in ev})
        elif t == "result":
            job.result = ev.get("data")
        elif t == "error":
            job.error = ev.get("message")

    @staticmethod
    def _sample_gpu(job):
        """Peak memory and average load while a training job runs (for the report)."""
        exe = shutil.which("nvidia-smi")
        if not exe:
            return
        while job.status in ("running", "paused"):
            try:
                out = subprocess.run([exe, "--query-gpu=memory.used,memory.total,utilization.gpu",
                                      "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
                used, total, util = [float(x) for x in out.splitlines()[0].split(",")]
                if job.status == "running":
                    g = job.gpu
                    g["peak_mb"], g["total_mb"] = max(g["peak_mb"], used), total
                    g["util_sum"] += util
                    g["samples"] += 1
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                return
            time.sleep(3)

    @staticmethod
    def _explain(job):
        tail = "\n".join(list(job.log)[-8:])
        if "CUDA out of memory" in tail or "OutOfMemory" in tail:
            return "그래픽카드 메모리가 부족합니다. 다른 프로그램을 닫거나 더 가벼운 설정으로 다시 해 보세요."
        return "작업 중 문제가 생겼습니다. 아래 기록을 확인해 주세요."


manager = JobManager()
