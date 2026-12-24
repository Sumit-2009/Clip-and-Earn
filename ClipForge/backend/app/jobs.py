"""Simple, durable local job queue.

Jobs are rows in SQLite.  Two worker threads ("lanes") pick them up so a long
analysis never blocks exporting clips, and the HTTP server never blocks at all.
Progress always reflects real work reported by the pipeline stages.
"""
from __future__ import annotations

import subprocess
import threading
import time
import traceback
from collections.abc import Callable
from typing import Any

from . import db

FINAL = {"completed", "failed", "cancelled"}
# Three lanes: long analyses, user exports, and background vertical previews never wait on each other.
LANES = {"process": "analysis", "render": "render", "zip": "render", "previews": "preview"}
# Exports are independent FFmpeg processes, so several run side by side (NVENC allows
# multiple sessions; decoding/filtering is spread over CPU cores).
LANE_WORKERS = {"analysis": 1, "render": 1, "preview": 1}
_claim_lock = threading.Lock()

_handlers: dict[str, Callable[[JobContext, dict], dict | None]] = {}
_cancel_flags: dict[str, threading.Event] = {}
_procs: dict[str, list[subprocess.Popen]] = {}
_wake = {lane: threading.Event() for lane in set(LANES.values())}
_started = False


class Cancelled(Exception):
    pass


def handler(kind: str):
    def deco(fn):
        _handlers[kind] = fn
        return fn
    return deco


class JobContext:
    def __init__(self, job: dict):
        self.job = job
        self.id = job["id"]
        self._last_write = 0.0
        self._stage_started = time.time()
        self._stage_progress0 = 0.0
        self._progress = 0.0
        self._status = job["status"]
        self._operation = ""
        self._log_buffer: list[str] = []
        self.cancel_event = _cancel_flags.setdefault(self.id, threading.Event())

    # -- cancellation -----------------------------------------------------------
    @property
    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def check(self) -> None:
        if self.cancel_event.is_set():
            raise Cancelled()

    def register(self, proc: subprocess.Popen) -> None:
        _procs.setdefault(self.id, []).append(proc)
        if self.cancelled:
            _kill(proc)

    def unregister(self, proc: subprocess.Popen) -> None:
        lst = _procs.get(self.id, [])
        if proc in lst:
            lst.remove(proc)

    # -- reporting ---------------------------------------------------------------
    def stage(self, status: str, operation: str = "") -> None:
        """Enter a new pipeline stage (one of the user-visible statuses)."""
        self.check()
        self._status = status
        self._operation = operation
        self._stage_started = time.time()
        self._stage_progress0 = self._progress
        self.log(f"[{status}] {operation}")
        self._flush(force=True, eta=None)

    def op(self, operation: str) -> None:
        self._operation = operation
        self._flush(force=True)

    def progress(self, value: float, operation: str | None = None) -> None:
        """Overall job progress 0..1 (monotonic)."""
        value = max(self._progress, min(1.0, float(value)))
        self._progress = value
        if operation is not None:
            self._operation = operation
        self._flush()

    def _eta(self) -> float | None:
        elapsed = time.time() - self._stage_started
        done = self._progress - self._stage_progress0
        if elapsed < 8 or done < 0.01:
            return None
        rate = done / elapsed
        remaining = (1.0 - self._progress) / rate if rate > 0 else None
        # Only shown for the current stage's rate; it is a rough estimate.
        return remaining

    def log(self, msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')}  {msg}"
        self._log_buffer.append(line)
        self._flush()

    def _flush(self, force: bool = False, eta: Any = "calc") -> None:
        t = time.time()
        if not force and t - self._last_write < 0.4:
            return
        self._last_write = t
        values: dict[str, Any] = {"status": self._status, "progress": round(self._progress, 4),
                                  "operation": self._operation}
        values["eta"] = self._eta() if eta == "calc" else eta
        db.update("jobs", self.id, values)
        if self._log_buffer:
            text = "\n".join(self._log_buffer) + "\n"
            self._log_buffer.clear()
            db.execute("UPDATE jobs SET log = substr(log || ?, -200000) WHERE id=?", [text, self.id])


def _kill(proc: subprocess.Popen) -> None:
    try:
        if proc.poll() is None:
            proc.kill()
    except OSError:
        pass


def enqueue(kind: str, name: str, payload: dict, project_id: str | None = None,
            clip_id: str | None = None) -> dict:
    job_id = db.new_id()
    db.insert("jobs", {"id": job_id, "kind": kind, "name": name, "project_id": project_id, "clip_id": clip_id,
                       "status": "queued", "progress": 0, "operation": "Waiting in queue", "payload": payload,
                       "result": {}, "log": "", "attempts": 0, "created_at": db.now()})
    _wake[LANES.get(kind, "render")].set()
    return db.get("jobs", job_id)  # type: ignore[return-value]


def cancel(job_id: str) -> dict | None:
    with _claim_lock:
        return _cancel(job_id)


def _cancel(job_id: str) -> dict | None:
    job = db.get("jobs", job_id)
    if not job or job["status"] in FINAL:
        return job
    if job["status"] == "queued":
        db.update("jobs", job_id, {"status": "cancelled", "operation": "Cancelled before start",
                                   "finished_at": db.now()})
    else:
        _cancel_flags.setdefault(job_id, threading.Event()).set()
        for p in list(_procs.get(job_id, [])):
            _kill(p)
        db.update("jobs", job_id, {"operation": "Cancelling…"})
    return db.get("jobs", job_id)


def retry(job_id: str) -> dict | None:
    # A second request must see the first transition before a worker can claim it.
    with _claim_lock:
        return _retry(job_id)


def _retry(job_id: str) -> dict | None:
    job = db.get("jobs", job_id)
    if not job or job["status"] not in ("failed", "cancelled"):
        return job
    _cancel_flags.pop(job_id, None)
    db.update("jobs", job_id, {"status": "queued", "progress": 0, "operation": "Waiting in queue (retry)",
                               "error": None, "eta": None, "finished_at": None, "started_at": None})
    db.execute("UPDATE jobs SET log = log || ? WHERE id=?", ["\n----- retry -----\n", job_id])
    if job["project_id"] and job["kind"] == "process":
        db.update("projects", job["project_id"], {"status": "processing"})
    _wake[LANES.get(job["kind"], "render")].set()
    return db.get("jobs", job_id)


def _next_job(lane: str) -> dict | None:
    kinds = [k for k, l in LANES.items() if l == lane]
    qs = ",".join("?" for _ in kinds)
    rows = db.query("jobs", f"status='queued' AND kind IN ({qs})", kinds, order="created_at ASC")
    return rows[0] if rows else None


def _run_job(job: dict) -> None:
    fn = _handlers.get(job["kind"])
    db.update("jobs", job["id"], {"status": "importing" if job["kind"] == "process" else "rendering",
                                  "progress": 0,
                                  "started_at": db.now(), "attempts": job["attempts"] + 1,
                                  "operation": "Starting"})
    ctx = JobContext(db.get("jobs", job["id"]))  # type: ignore[arg-type]
    try:
        if fn is None:
            raise RuntimeError(f"No handler for job kind {job['kind']}")
        result = fn(ctx, ctx.job) or {}
        ctx._flush(force=True)
        db.update("jobs", job["id"], {"status": "completed", "progress": 1.0, "operation": "Done", "eta": None,
                                      "result": result, "finished_at": db.now()})
    except Cancelled:
        ctx.log("Cancelled by user")
        ctx._flush(force=True)
        db.update("jobs", job["id"], {"status": "cancelled", "operation": "Cancelled", "eta": None,
                                      "finished_at": db.now()})
        _on_end(job, "cancelled")
    except Exception as e:  # noqa: BLE001 - every failure must surface in the UI
        tb = traceback.format_exc()
        ctx.log("ERROR: " + str(e))
        ctx._flush(force=True)
        db.update("jobs", job["id"], {"status": "failed", "error": f"{e}\n\n{tb}", "operation": "Failed",
                                      "eta": None, "finished_at": db.now()})
        _on_end(job, "failed", str(e))
    finally:
        _procs.pop(job["id"], None)
        _cancel_flags.pop(job["id"], None)


_end_hooks: list[Callable[[dict, str, str | None], None]] = []


def on_end(fn):
    _end_hooks.append(fn)
    return fn


def _on_end(job: dict, status: str, error: str | None = None) -> None:
    for fn in _end_hooks:
        try:
            fn(job, status, error)
        except Exception:  # noqa: BLE001
            traceback.print_exc()


def _claim(lane: str) -> dict | None:
    """Atomically take the oldest queued job of a lane (several workers share a lane)."""
    with _claim_lock:
        job = _next_job(lane)
        if job is not None:
            db.update("jobs", job["id"], {"status": "importing" if job["kind"] == "process" else "rendering",
                                          "operation": "Starting"})
        return job


def _worker(lane: str) -> None:
    while True:
        job = _claim(lane)
        if job is None:
            _wake[lane].wait(timeout=2.0)
            _wake[lane].clear()
            continue
        _run_job(job)


def start_workers() -> None:
    global _started
    if _started:
        return
    _started = True
    # Jobs that were running when the app stopped cannot be resumed mid-stage;
    # mark them failed so the user can press Retry (stages reuse cached results).
    for j in db.query("jobs", "status NOT IN ('queued','completed','failed','cancelled')"):
        db.update("jobs", j["id"], {"status": "failed", "operation": "Interrupted",
                                    "error": "The application was closed while this job was running. "
                                             "Press Retry to continue — finished steps are reused.",
                                    "finished_at": db.now()})
        _on_end(j, "failed", "interrupted")
    for lane in _wake:
        for k in range(LANE_WORKERS.get(lane, 1)):
            threading.Thread(target=_worker, args=(lane,), name=f"worker-{lane}-{k}", daemon=True).start()
