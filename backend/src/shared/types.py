"""
Shared Type Aliases
===================

Common type aliases used across the codebase.
Keeps type annotations DRY and consistent.
"""

from typing import Any
from uuid import UUID

# JSON-serializable dictionary (common in request/response handling)
JsonDict = dict[str, Any]

# Entity identifier
EntityId = UUID
