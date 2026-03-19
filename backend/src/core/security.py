"""
ModelMesh Security Utilities
============================

WHY THIS EXISTS:
    API key management needs:
    1. Hashing — store only the hash, never the plaintext key
    2. Generation — create cryptographically secure API keys
    3. Prefix extraction — show "mm_sk_abc..." so users can identify keys

    This keeps security logic in one place, testable, and reusable.

WHY hash API keys and not store plaintext:
    If the database leaks, plaintext keys = immediate full compromise.
    Hashed keys are useless without the original — same principle as passwords.
    Unlike passwords, we use SHA-256 (not bcrypt) because:
    - API keys are high-entropy (generated, not user-chosen)
    - No brute-force risk (256-bit random key)
    - SHA-256 is fast — important for per-request auth checks

DESIGN:
    Keys follow the format: mm_sk_{random_hex}
    - "mm" = ModelMesh (identifies the system)
    - "sk" = secret key (distinguishes from other token types)
    - Prefix "mm_sk_" + first 8 chars stored for display (helps user identify keys)
"""

import hashlib
import secrets


# Key format: mm_sk_{40 hex chars} = total ~46 chars
API_KEY_PREFIX = "mm_sk_"
API_KEY_RANDOM_BYTES = 20  # 20 bytes = 40 hex chars = 160 bits of entropy


def generate_api_key() -> str:
    """
    Generate a new API key.

    Format: mm_sk_{40 random hex characters}
    Example: mm_sk_a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2

    160 bits of entropy — more than sufficient for API authentication.
    """
    random_part = secrets.token_hex(API_KEY_RANDOM_BYTES)
    return f"{API_KEY_PREFIX}{random_part}"


def hash_api_key(key: str) -> str:
    """
    Hash an API key using SHA-256.

    WHY SHA-256 and not bcrypt:
        API keys are machine-generated with 160 bits of entropy.
        There's no brute-force risk, so we don't need bcrypt's deliberate slowness.
        SHA-256 is fast (micro-seconds), which matters when we hash on every request.
    """
    return hashlib.sha256(key.encode()).hexdigest()


def get_key_prefix(key: str) -> str:
    """
    Extract a display-safe prefix from an API key.

    Returns: "mm_sk_a1b2c3d4..." (first 8 chars of the random part)
    This lets users identify which key they're looking at without exposing the full key.
    """
    return key[:14] + "..."  # "mm_sk_" (6) + 8 random chars + "..."
