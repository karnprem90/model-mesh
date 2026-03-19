"""
ModelMesh Error Hierarchy
=========================

WHY THIS EXISTS:
    A unified error model ensures that EVERY error in the system:
    1. Has a consistent structure (code, message, details)
    2. Maps to a specific HTTP status code
    3. Is serializable to a consistent JSON response
    4. Can be caught by a single exception handler in FastAPI

    Without this, you get:
    - Random exceptions with no status code
    - Inconsistent error JSON shapes across endpoints
    - try/except blocks that catch Exception and return 500 for everything

DESIGN:
    Base exception class → domain-specific subclasses.
    Each subclass sets its own status_code and error_code.
    A single FastAPI exception handler catches ModelMeshError and returns
    a consistent JSON response body.

PATTERN:
    Error Hierarchy — a tree of exception classes that mirror business error categories.
    This is standard in production Python services (Stripe, GitHub, etc.).

HOW TO ADD NEW ERRORS:
    1. Create a subclass of ModelMeshError or one of its children
    2. Set the status_code and error_code
    3. That's it — the global handler picks it up automatically
"""

from typing import Any


class ModelMeshError(Exception):
    """
    Base exception for all ModelMesh errors.

    Every custom exception in the system extends this.
    The global exception handler catches this type and converts it to HTTP response.
    """

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"
    message: str = "An internal error occurred"

    def __init__(
        self,
        message: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.__class__.message
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a consistent error response body."""
        result: dict[str, Any] = {
            "error": {
                "code": self.error_code,
                "message": self.message,
            }
        }
        if self.details:
            result["error"]["details"] = self.details
        return result


# ── Authentication / Authorization ──────────────────────────────


class AuthenticationError(ModelMeshError):
    status_code = 401
    error_code = "AUTHENTICATION_ERROR"
    message = "Invalid or missing API key"


class AuthorizationError(ModelMeshError):
    status_code = 403
    error_code = "AUTHORIZATION_ERROR"
    message = "You do not have permission to perform this action"


# ── Resource Errors ─────────────────────────────────────────────


class NotFoundError(ModelMeshError):
    status_code = 404
    error_code = "NOT_FOUND"
    message = "The requested resource was not found"


class ConflictError(ModelMeshError):
    status_code = 409
    error_code = "CONFLICT"
    message = "The resource already exists or conflicts with current state"


# ── Validation ──────────────────────────────────────────────────


class ValidationError(ModelMeshError):
    status_code = 422
    error_code = "VALIDATION_ERROR"
    message = "The request contains invalid data"


# ── Rate Limiting ───────────────────────────────────────────────


class RateLimitExceededError(ModelMeshError):
    status_code = 429
    error_code = "RATE_LIMIT_EXCEEDED"
    message = "Rate limit exceeded. Please retry after some time."


# ── Provider Errors ─────────────────────────────────────────────


class ProviderError(ModelMeshError):
    """Base for all LLM provider-related errors."""

    status_code = 502
    error_code = "PROVIDER_ERROR"
    message = "An error occurred while communicating with the LLM provider"


class ProviderTimeoutError(ProviderError):
    status_code = 504
    error_code = "PROVIDER_TIMEOUT"
    message = "The LLM provider request timed out"


class ProviderRateLimitError(ProviderError):
    status_code = 429
    error_code = "PROVIDER_RATE_LIMITED"
    message = "The LLM provider rate limited the request"


class ProviderUnavailableError(ProviderError):
    status_code = 503
    error_code = "PROVIDER_UNAVAILABLE"
    message = "The LLM provider is currently unavailable"


class AllProvidersFailedError(ProviderError):
    status_code = 502
    error_code = "ALL_PROVIDERS_FAILED"
    message = "All providers and fallbacks have failed"


# ── Model / Routing ─────────────────────────────────────────────


class ModelNotFoundError(NotFoundError):
    error_code = "MODEL_NOT_FOUND"
    message = "The requested model was not found in the registry"


class NoRouteFoundError(ModelMeshError):
    status_code = 400
    error_code = "NO_ROUTE_FOUND"
    message = "No suitable model could be resolved for this request"
