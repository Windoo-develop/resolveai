"""FastAPI entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from resolveai.api.middleware import ErrorLoggingMiddleware, OptionalAuthMiddleware, RequestLoggingMiddleware, configure_logging
from resolveai.api.routes.dashboard import router as dashboard_router
from resolveai.api.routes.tickets import router as tickets_router
from resolveai.api.routes.webhook import router as webhook_router
from resolveai.bot.main import shutdown_bot
from resolveai.config import get_settings
from resolveai.db.session import dispose_db, init_db
from resolveai.memory.short_term import get_short_term_memory

configure_logging()
logger = structlog.get_logger()
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize shared resources on startup and close them on shutdown."""

    await init_db()
    get_short_term_memory()
    logger.info("app.started")
    yield
    try:
        await get_short_term_memory().close()
    except Exception as exc:  # pragma: no cover - shutdown safety net
        logger.warning("memory.short_term.close_failed", error=str(exc))
    await shutdown_bot()
    await dispose_db()
    logger.info("app.stopped")


app = FastAPI(
    title="ResolveAI",
    version="1.0.0",
    debug=settings.debug,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(ErrorLoggingMiddleware)
app.add_middleware(OptionalAuthMiddleware)
app.add_middleware(RequestLoggingMiddleware)

app.include_router(webhook_router)
app.include_router(tickets_router)
app.include_router(dashboard_router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return consistent JSON errors for unhandled exceptions."""

    logger.exception("app.exception", path=request.url.path, error=str(exc))
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/health")
async def healthcheck() -> dict[str, str]:
    """Simple liveness probe."""

    return {"status": "healthy"}

