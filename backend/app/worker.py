"""Single background worker. Run with:  python -m app.worker

One worker only: SQLite favours one writer. Tasks are claimed atomically; heartbeats let a restart
recover or flag work that was interrupted.
"""
from __future__ import annotations

import asyncio
import logging
import signal

from .core.database import get_engine, session_scope
from .core.logging import configure_logging
from .models import AgentRun
from .models.base import utcnow
from .services.agent.pipeline import run_agent
from .tasks import queue

log = logging.getLogger("hirecheck.worker")


async def handle(task: dict) -> None:
    if task["task_type"] == "agent_run":
        await run_agent(task["payload"]["run_id"], heartbeat=lambda: queue.heartbeat(task["id"]))
    else:
        raise ValueError(f"Unknown task type {task['task_type']}")


async def process_one() -> bool:
    """Claim and run one task. Returns False when the queue is empty."""
    task = queue.claim_next()
    if task is None:
        return False
    try:
        await handle(task)
        queue.finish(task["id"], ok=True)
    except Exception as e:
        log.exception("task %s failed", task["id"])
        queue.finish(task["id"], ok=False, error=f"{type(e).__name__}: {e}")
    return True


def _fail_orphaned_runs() -> None:
    """A run still RUNNING whose task was marked interrupted cannot continue; say so instead of hanging."""
    from sqlalchemy import select

    from .models import BackgroundTask

    with session_scope() as db:
        for r in db.scalars(select(AgentRun).where(AgentRun.status == "RUNNING")):
            t = db.scalar(select(BackgroundTask).where(BackgroundTask.task_type == "agent_run", BackgroundTask.status.in_(("queued", "running"))).where(BackgroundTask.payload["run_id"].as_string() == r.id))
            if t is None:
                r.status, r.error, r.completed_at = "FAILED", "The worker stopped while this run was in progress. Nothing was sent. Start a new run.", utcnow()


async def run_loop(stop: asyncio.Event) -> None:
    """Claim and run tasks until `stop` is set. Shared by the standalone worker and the in-process mode."""
    log.info("HireCheck worker started (id %s)", queue.WORKER_ID)
    while not stop.is_set():
        did = await process_one()
        if not did:
            try:
                await asyncio.wait_for(stop.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                pass
    log.info("Worker stopped")


async def main() -> None:
    configure_logging()
    get_engine()
    queue.recover_interrupted()
    _fail_orphaned_runs()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            signal.signal(sig, lambda *_: stop.set())
    await run_loop(stop)


if __name__ == "__main__":
    asyncio.run(main())
