"""Custom API middleware."""

from __future__ import annotations

import logging
import os
import time
from uuid import uuid4

import structlog
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = structlog.get_logger()


def configure_logging() -> None:
    """Configure stdlib logging + structlog once."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
    )
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every request and attach a request id."""

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("x-request-id", str(uuid4()))
        started = time.perf_counter()

        try:
            response = await call_next(request)
        finally:
            duration_ms = int((time.perf_counter() - started) * 1000)
            logger.info(
                "http.request",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                duration_ms=duration_ms,
                client=getattr(request.client, "host", None),
            )

        response.headers["X-Request-ID"] = request_id
        return response


class OptionalAuthMiddleware(BaseHTTPMiddleware):
    """Protect operational endpoints when an internal API key is configured."""

    PROTECTED_PREFIXES = ("/tickets", "/dashboard")

    async def dispatch(self, request: Request, call_next) -> Response:
        expected_api_key = os.getenv("RESOLVEAI_INTERNAL_API_KEY")
        if expected_api_key and request.url.path.startswith(self.PROTECTED_PREFIXES):
            provided_api_key = request.headers.get("x-api-key")
            if provided_api_key != expected_api_key:
                return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
        return await call_next(request)


class ErrorLoggingMiddleware(BaseHTTPMiddleware):
    """Log uncaught middleware-level exceptions."""

    async def dispatch(self, request: Request, call_next) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:  # pragma: no cover - safety net
            logger.exception("http.unhandled_exception", path=request.url.path, error=str(exc))
            raise

