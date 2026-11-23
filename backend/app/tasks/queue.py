"""SQLite-backed task queue. One worker process; tasks are claimed atomically.

Interrupted work (a worker died mid-task) is detected through a stale heartbeat and marked
`interrupted` rather than silently retried, so non-idempotent external actions are never repeated.
"""
from __future__ import annotations

import logging
import os
import socket
from datetime import timedelta

from sqlalchemy import select, update

from ..core.database import session_scope
from ..models import BackgroundTask
from ..models.base import utcnow

log = logging.getLogger(__name__)

WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
STALE_AFTER = timedelta(minutes=5)

# Task types that may be safely retried automatically (idempotent). Everything else is marked interrupted.
RETRYABLE = {"agent_run"}


def enqueue(db, task_type: str, payload: dict, user_id: str | None = None, max_attempts: int = 2) -> BackgroundTask:
    t = BackgroundTask(task_type=task_type, payload=payload, user_id=user_id, max_attempts=max_attempts)
    db.add(t)
    db.flush()
    return t


def claim_next(worker_id: str = WORKER_ID) -> dict | None:
    """Atomically claim one queued task. Returns a plain dict so the session can be closed."""
    with session_scope() as db:
        now = utcnow()
        candidate = db.scalar(
            select(BackgroundTask)
            .where(BackgroundTask.status == "queued", BackgroundTask.run_after <= now)
            .order_by(BackgroundTask.created_at)
            .limit(1)
        )
        if candidate is None:
            return None
        # Conditional UPDATE: only one claimant can flip queued -> running.
        res = db.execute(
            update(BackgroundTask)
            .where(BackgroundTask.id == candidate.id, BackgroundTask.status == "queued")
            .values(status="running", locked_by=worker_id, heartbeat_at=now, started_at=now, attempts=BackgroundTask.attempts + 1)
        )
        if res.rowcount != 1:
            return None
        return {"id": candidate.id, "task_type": candidate.task_type, "payload": candidate.payload, "user_id": candidate.user_id}


def heartbeat(task_id: str) -> None:
    with session_scope() as db:
        db.execute(update(BackgroundTask).where(BackgroundTask.id == task_id).values(heartbeat_at=utcnow()))


def finish(task_id: str, *, ok: bool, result: dict | None = None, error: str = "") -> None:
    with session_scope() as db:
        t = db.get(BackgroundTask, task_id)
        if t is None:
            return
        t.status = "done" if ok else "failed"
        t.result = result or {}
        t.error = error[:2000]
        t.completed_at = utcnow()


def recover_interrupted() -> int:
    """Called at API/worker start: running tasks whose heartbeat went stale are re-queued if safe, else flagged."""
    n = 0
    with session_scope() as db:
        cutoff = utcnow() - STALE_AFTER
        for t in db.scalars(select(BackgroundTask).where(BackgroundTask.status == "running")):
            hb = t.heartbeat_at
            if hb is not None and hb.tzinfo is None:
                from datetime import timezone

                hb = hb.replace(tzinfo=timezone.utc)
            if hb is None or hb < cutoff:
                if t.task_type in RETRYABLE and t.attempts < t.max_attempts:
                    t.status, t.locked_by = "queued", ""
                else:
                    t.status, t.error = "interrupted", "Worker stopped before this task finished."
                    t.completed_at = utcnow()
                n += 1
    if n:
        log.warning("Recovered %s stale task(s)", n)
    return n
