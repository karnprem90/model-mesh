"""
Shared Utilities
================

Pure utility functions with no dependencies on other modules.
Keep this file small — if a utility is domain-specific, it belongs in that module.
"""

import hashlib
import json
from typing import Any


def generate_cache_key(prefix: str, data: dict[str, Any]) -> str:
    """
    Generate a deterministic cache key from a dictionary.

    Used for exact-match response caching.
    The key is a SHA-256 hash of the sorted JSON representation,
    ensuring consistent keys regardless of dict key ordering.
    """
    serialized = json.dumps(data, sort_keys=True, default=str)
    hash_value = hashlib.sha256(serialized.encode()).hexdigest()
    return f"{prefix}:{hash_value}"
