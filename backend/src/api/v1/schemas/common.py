"""
ModelMesh Common API Schemas
============================

WHY THIS EXISTS:
    Every API response should follow a consistent shape. Clients should be able to:
    - Always check response.data for the payload
    - Always check response.error for error details
    - Always check response.meta for pagination/extra info

    Without this, each endpoint invents its own response format and clients
    can't write generic error handling.

DESIGN:
    Two base response schemas:
    1. SuccessResponse — wraps data + optional meta
    2. ErrorResponse — wraps error with code + message + details

    All route handlers return SuccessResponse.
    The global exception handler returns ErrorResponse.
"""

from datetime import datetime
from typing import Any, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class PaginationMeta(BaseModel):
    """Pagination metadata for list endpoints."""

    total: int
    page: int
    page_size: int
    total_pages: int


class SuccessResponse(BaseModel, Generic[T]):
    """
    Standard success response wrapper.

    Every successful API response returns:
    {
        "data": <the actual payload>,
        "meta": <optional pagination or extra info>
    }
    """

    data: T
    meta: PaginationMeta | dict[str, Any] | None = None


class ErrorDetail(BaseModel):
    """Structured error information."""

    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    """
    Standard error response wrapper.

    Every error response returns:
    {
        "error": {
            "code": "SOME_ERROR_CODE",
            "message": "Human-readable explanation",
            "details": { ... optional extra context ... }
        }
    }
    """

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "ok"
    service: str = "modelmesh"
    version: str = "0.1.0"
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Readiness check response — includes dependency status."""

    status: str
    database: str
    redis: str
    timestamp: datetime


# ── Base schema for DB entities ──────────────────────────────────


class BaseSchema(BaseModel):
    """Base for all entity schemas — enables ORM mode."""

    model_config = ConfigDict(from_attributes=True)


class BaseEntitySchema(BaseSchema):
    """Base for entity responses that include id and timestamps."""

    id: UUID
    created_at: datetime
    updated_at: datetime
