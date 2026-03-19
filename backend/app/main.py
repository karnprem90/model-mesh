"""
ModelMesh — FastAPI Application Factory
=======================================

WHY AN APP FACTORY:
    The "app factory" pattern creates the FastAPI instance inside a function
    (or module), wiring up all middleware, routers, exception handlers, and
    lifecycle events in one place.

    Benefits:
    - Single entry point — you read main.py to understand "what happens at startup"
    - Testable — tests can create a fresh app instance with overridden config
    - Clean separation — startup/shutdown logic lives here, not scattered in modules

WHY lifespan and not @app.on_event:
    @app.on_event("startup") is deprecated in FastAPI. The lifespan
    context manager is the modern replacement — it gives you:
    - Guaranteed cleanup (shutdown code runs even on crash)
    - Type-safe state passing via app.state
    - Works correctly with test clients

HOW THIS FITS IN THE ARCHITECTURE:
    main.py imports from core/ (config, logging, cache, telemetry, errors)
    and from api/ (routers). It NEVER imports from modules/ directly —
    that's the router's job.

    ┌──────────┐
    │  main.py │ → imports core/ + api/
    └────┬─────┘
         │ includes
         ▼
    ┌──────────┐
    │ api/v1/  │ → imports modules/
    │ router   │
    └──────────┘
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.v1.router import api_v1_router, health_router
from src.api.middleware.observability import ObservabilityMiddleware
from src.core.cache import redis_client
from src.core.config import get_settings
from src.core.errors import ModelMeshError
from src.core.logging import get_logger, setup_logging
from src.core.telemetry import setup_telemetry

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan — runs startup and shutdown logic.

    Startup:
    1. Set up structured logging
    2. Connect to Redis
    3. Log that we're ready

    Shutdown:
    1. Disconnect from Redis
    2. Log clean shutdown

    WHY here and not in each module:
        Centralized lifecycle management makes it obvious what happens
        at startup/shutdown. If Redis connection fails, the app doesn't
        start — fail fast.
    """
    settings = get_settings()

    # ── Startup ──────────────────────────────────────────
    setup_logging()
    logger.info(
        "app_starting",
        app_name=settings.app_name,
        env=settings.app_env,
        debug=settings.debug,
    )

    # Connect to Redis
    await redis_client.connect()

    logger.info("app_started", app_name=settings.app_name)

    yield  # App is running, serving requests

    # ── Shutdown ─────────────────────────────────────────
    logger.info("app_shutting_down")
    await redis_client.disconnect()
    logger.info("app_stopped")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    This is the main entry point. uvicorn calls this function.
    """
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        description="Unified LLM Gateway and Control Plane",
        version="0.1.0",
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
        lifespan=lifespan,
    )

    # ── Middleware ────────────────────────────────────────
    # CORS — allow the frontend (Next.js on :3000) to call the backend
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Observability — request logging, request ID, timing headers
    app.add_middleware(ObservabilityMiddleware)

    # ── Exception Handlers ───────────────────────────────
    @app.exception_handler(ModelMeshError)
    async def modelmesh_error_handler(request: Request, exc: ModelMeshError) -> JSONResponse:
        """
        Global handler for all ModelMeshError subclasses.

        ANY exception that extends ModelMeshError is caught here and
        converted to a consistent JSON response. No try/except needed
        in individual route handlers.

        This is the payoff from the error hierarchy in core/errors.py:
        one handler covers AuthenticationError, NotFoundError, ProviderError, etc.
        """
        logger.warning(
            "request_error",
            error_code=exc.error_code,
            status_code=exc.status_code,
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_dict(),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        """
        Catch-all for unhandled exceptions.

        This ensures we NEVER leak stack traces to clients in production.
        The error is logged with full traceback for debugging.
        """
        logger.error("unhandled_exception", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred",
                }
            },
        )

    # ── Routers ──────────────────────────────────────────
    # Health routes at root level (not versioned)
    app.include_router(health_router)

    # All API v1 routes
    app.include_router(api_v1_router)

    # ── Telemetry ────────────────────────────────────────
    setup_telemetry(app)

    return app


# Create the app instance — uvicorn references this
app = create_app()
