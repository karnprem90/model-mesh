"""
ModelMesh Structured Logging
============================

WHY STRUCTURED LOGGING:
    Traditional logging: "User 123 created project abc at 2024-01-01"
    Structured logging:  {"event": "project_created", "user_id": 123, "project": "abc", "ts": "..."}

    Structured logs are:
    - Machine-parseable (grep, jq, Datadog, Elasticsearch can index them)
    - Queryable (find all events for user_id=123)
    - Consistent (every log has the same shape)

    In production, you NEED structured logs. Plain text logs are useless at scale.

WHY structlog:
    - Adds context (request_id, project_id) that flows through the entire request
    - JSON output for production, pretty-printed for development
    - Integrates with stdlib logging (libraries that use logging.getLogger still work)
    - Battle-tested (used by Mozilla, ESA, major Python shops)

    Alternatives:
    - stdlib logging + json formatter: Works, but manual context propagation
    - loguru: Nice API, but less control over output format and no stdlib integration

USAGE:
    from src.core.logging import get_logger
    logger = get_logger(__name__)
    logger.info("request_received", method="POST", path="/chat/completions")
"""

import logging
import sys

import structlog
from structlog.types import Processor

from src.core.config import get_settings


def setup_logging() -> None:
    """
    Configure structlog for the entire application.

    Call this once at startup (in main.py).

    Development: Pretty-printed, colored output for readability.
    Production: JSON lines for machine parsing and log aggregation.
    """
    settings = get_settings()

    # Shared processors — these run for every log event
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,  # Merge request-scoped context
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    if settings.is_development:
        # Pretty console output for local development
        renderer: Processor = structlog.dev.ConsoleRenderer(colors=True)
    else:
        # JSON output for production (parseable by log aggregators)
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Configure stdlib logging to use structlog's formatter
    # This means third-party libraries (uvicorn, sqlalchemy) also get structured output
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(settings.log_level.upper())

    # Quiet noisy loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.DEBUG if settings.debug else logging.WARNING
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Get a named, structured logger.

    Usage:
        logger = get_logger(__name__)
        logger.info("something_happened", key="value")
    """
    return structlog.get_logger(name)
