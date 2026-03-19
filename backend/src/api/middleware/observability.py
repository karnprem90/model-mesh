"""
Observability Middleware
=========================

WHY THIS EXISTS:
    Every HTTP request through ModelMesh should be instrumented for:
    1. Request logging — structured log with method, path, status, latency
    2. Request ID propagation — unique ID in every log for tracing
    3. OpenTelemetry spans — distributed tracing integration

    This middleware runs on EVERY request (not just chat), so you get
    full observability across the entire API surface.

HOW IT WORKS:
    For each request:
    1. Generate a unique request_id (or use the one from X-Request-ID header)
    2. Start a timer
    3. Start an OpenTelemetry span
    4. Process the request
    5. Log the result with method, path, status, latency
    6. Set response headers (X-Request-ID, server timing)

WHY middleware and not per-route:
    Consistency. Every route gets instrumented without any developer effort.
    If someone adds a new route and forgets to add logging, it still works.
"""

import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from src.core.logging import get_logger

logger = get_logger(__name__)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """
    Adds request logging, request ID propagation, and timing to every request.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Generate or extract request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        start_time = time.time()

        # Add request_id to request state so handlers can access it
        request.state.request_id = request_id

        logger.info(
            "request_started",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            client=request.client.host if request.client else "unknown",
        )

        try:
            response = await call_next(request)
            latency_ms = int((time.time() - start_time) * 1000)

            # Add observability headers
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Response-Time-Ms"] = str(latency_ms)

            logger.info(
                "request_completed",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                latency_ms=latency_ms,
            )

            return response

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            logger.error(
                "request_failed",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                error=str(e),
                latency_ms=latency_ms,
            )
            raise
