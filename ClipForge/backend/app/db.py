"""SQLite persistence layer (projects, clips, jobs, exports).

A single connection per thread is used, WAL mode keeps readers from blocking the
worker threads that write progress updates.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterable
from typing import Any

from .config import DB_PATH

_local = threading.local()
_write_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL, run TEXT DEFAULT '',
    attempts INTEGER DEFAULT 0, next REAL DEFAULT 0, added REAL, message TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS preferences (id TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source_type TEXT NOT NULL,           -- youtube | local | livestream
    source_url TEXT,
    source_path TEXT,                    -- original file (imported or referenced)
    media_path TEXT,                     -- the file used for processing
    proxy_path TEXT,                     -- browser-playable preview
    status TEXT NOT NULL DEFAULT 'draft',-- draft|processing|ready|failed|cancelled
    duration REAL,
    width INTEGER,
    height INTEGER,
    fps REAL,
    file_size INTEGER,
    thumbnail_path TEXT,
    meta TEXT NOT NULL DEFAULT '{}',     -- probe / yt metadata
    settings TEXT NOT NULL DEFAULT '{}', -- clip preferences
    caption_style TEXT NOT NULL DEFAULT '{}',
    analysis TEXT NOT NULL DEFAULT '{}', -- summary of analysis results
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS clips (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL DEFAULT 0,
    start REAL NOT NULL,
    end REAL NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    score REAL NOT NULL DEFAULT 0,
    scores TEXT NOT NULL DEFAULT '{}',
    tags TEXT NOT NULL DEFAULT '[]',     -- moment categories
    transcript TEXT NOT NULL DEFAULT '',
    words TEXT,                          -- edited word list (json) or NULL = from source
    social TEXT NOT NULL DEFAULT '{}',   -- hook/shorts_title/description/hashtags/caption
    edit TEXT NOT NULL DEFAULT '{}',     -- layout/crop/caption overrides
    status TEXT NOT NULL DEFAULT 'suggested', -- suggested|selected|rejected
    origin TEXT NOT NULL DEFAULT 'auto',
    thumbnail_path TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_clips_project ON clips(project_id);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,                  -- process | render | zip
    name TEXT NOT NULL,
    project_id TEXT,
    clip_id TEXT,
    status TEXT NOT NULL DEFAULT 'queued',
    progress REAL NOT NULL DEFAULT 0,
    operation TEXT NOT NULL DEFAULT '',
    eta REAL,
    payload TEXT NOT NULL DEFAULT '{}',
    result TEXT NOT NULL DEFAULT '{}',
    error TEXT,
    log TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE TABLE IF NOT EXISTS exports (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    clip_id TEXT NOT NULL,
    job_id TEXT,
    path TEXT NOT NULL,
    settings TEXT NOT NULL DEFAULT '{}',
    file_size INTEGER,
    duration REAL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_exports_clip ON exports(clip_id);
"""

JSON_FIELDS = {
    "projects": {"meta", "settings", "caption_style", "analysis"},
    "clips": {"scores", "tags", "words", "social", "edit"},
    "jobs": {"payload", "result"},
    "exports": {"settings"},
}


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA synchronous=NORMAL")
        _local.conn = c
    return c


def init_db() -> None:
    with _write_lock:
        c = conn()
        if c.execute("PRAGMA user_version").fetchone()[0] < 5:
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='projects'").fetchone():
                backup=DB_PATH.with_name(f"before-desktop-{time.time_ns()}.db")
                with sqlite3.connect(backup) as target:
                    c.backup(target)
                target.close()
            c.executescript("BEGIN;"+SCHEMA+"PRAGMA user_version=5;COMMIT;")
        else:
            c.executescript(SCHEMA)
        c.commit()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> float:
    return time.time()


def _decode(table: str, row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    for f in JSON_FIELDS.get(table, ()):
        if f in d and d[f] is not None:
            try:
                d[f] = json.loads(d[f])
            except (TypeError, ValueError):
                pass
    return d


def _encode(table: str, values: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for k, v in values.items():
        if k in JSON_FIELDS.get(table, ()) and v is not None and not isinstance(v, str):
            out[k] = json.dumps(v)
        else:
            out[k] = v
    return out


def insert(table: str, values: dict[str, Any]) -> None:
    v = _encode(table, values)
    cols = ",".join(v.keys())
    qs = ",".join("?" for _ in v)
    with _write_lock:
        c = conn()
        c.execute(f"INSERT INTO {table} ({cols}) VALUES ({qs})", list(v.values()))
        c.commit()


def update(table: str, row_id: str, values: dict[str, Any]) -> None:
    if not values:
        return
    v = _encode(table, values)
    sets = ",".join(f"{k}=?" for k in v)
    with _write_lock:
        c = conn()
        c.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*v.values(), row_id])
        c.commit()


def delete(table: str, row_id: str) -> None:
    with _write_lock:
        c = conn()
        c.execute(f"DELETE FROM {table} WHERE id=?", [row_id])
        c.commit()


def execute(sql: str, params: Iterable[Any] = ()) -> None:
    with _write_lock:
        c = conn()
        c.execute(sql, list(params))
        c.commit()


def get(table: str, row_id: str) -> dict[str, Any] | None:
    row = conn().execute(f"SELECT * FROM {table} WHERE id=?", [row_id]).fetchone()
    return _decode(table, row)


def query(table: str, where: str = "", params: Iterable[Any] = (), order: str = "") -> list[dict[str, Any]]:
    sql = f"SELECT * FROM {table}"
    if where:
        sql += f" WHERE {where}"
    if order:
        sql += f" ORDER BY {order}"
    rows = conn().execute(sql, list(params)).fetchall()
    return [_decode(table, r) for r in rows]  # type: ignore[misc]


def scalar(sql: str, params: Iterable[Any] = ()) -> Any:
    row = conn().execute(sql, list(params)).fetchone()
    return row[0] if row else None
