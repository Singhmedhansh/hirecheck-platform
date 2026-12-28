from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.deps import allowed_origins
from .api.v1 import router as api_router
from .core.config import get_settings
from .core.database import get_engine
from .core.logging import configure_logging

log = logging.getLogger("hirecheck")

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


def start_keep_awake():
    """Until KEEP_AWAKE_UNTIL, request our own public URL so an idle free host does not sleep and wipe its disk."""
    import asyncio
    from datetime import datetime, timezone

    import httpx

    s = get_settings()
    if not (s.keep_awake_until and s.render_external_url):
        return None
    try:
        until = datetime.fromisoformat(s.keep_awake_until)
    except ValueError:
        log.warning("KEEP_AWAKE_UNTIL is not a valid ISO time; ignoring it")
        return None
    until = until if until.tzinfo else until.replace(tzinfo=timezone.utc)

    async def loop():
        async with httpx.AsyncClient(timeout=30) as client:
            while datetime.now(timezone.utc) < until:
                await asyncio.sleep(300)
                try:
                    await client.get(f"{s.render_external_url}/api/v1/health")
                except httpx.HTTPError:
                    log.warning("keep-awake request failed")

    return asyncio.create_task(loop())


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    get_engine()
    from .tasks.queue import recover_interrupted

    recover_interrupted()
    stop = task = None
    awake = start_keep_awake()
    if get_settings().run_worker_in_process:
        # Single-process hosting (e.g. a free web service with no separate worker). Use ONE instance only.
        import asyncio

        from .worker import _fail_orphaned_runs, run_loop

        _fail_orphaned_runs()
        stop = asyncio.Event()
        task = asyncio.create_task(run_loop(stop))
    try:
        yield
    finally:
        if awake is not None:
            awake.cancel()
        if stop is not None and task is not None:
            stop.set()
            await task


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="HireCheck API", version="1.0.0", lifespan=lifespan, docs_url="/docs", redoc_url=None)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(allowed_origins()),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def csrf_guard(request: Request, call_next):
        """State-changing requests must come from our own frontend: a custom header (which cross-site
        forms cannot send) plus, when the browser sends one, an allowed Origin."""
        if request.method in MUTATING and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin")
            if origin and origin not in allowed_origins():
                return JSONResponse({"detail": "Request origin not allowed."}, status_code=403)
            if request.headers.get("x-requested-with") != "hirecheck":
                return JSONResponse({"detail": "Missing request header."}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("Unhandled error")  # stack trace stays in the server log only
        return JSONResponse({"detail": "Something went wrong on our side. Try again."}, status_code=500)

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
