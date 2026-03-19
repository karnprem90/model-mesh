"""
Pagination Helpers
==================

Reusable pagination logic for list endpoints.
Keeps pagination consistent across all routes.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, Field


class PaginationParams(BaseModel):
    """Query parameters for paginated endpoints."""

    page: int = Field(default=1, ge=1, description="Page number (1-indexed)")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")

    @property
    def offset(self) -> int:
        """Calculate SQL OFFSET from page number."""
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        """Alias for page_size (used in SQL LIMIT)."""
        return self.page_size


def paginate_meta(total: int, params: PaginationParams) -> dict:
    """Build pagination metadata for the response."""
    return {
        "total": total,
        "page": params.page,
        "page_size": params.page_size,
        "total_pages": math.ceil(total / params.page_size) if total > 0 else 0,
    }
