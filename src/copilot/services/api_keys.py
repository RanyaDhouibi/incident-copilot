"""Creation and hashing of API keys. A key is shown once, only its hash is stored."""

import hashlib
import secrets

KEY_PREFIX = "icp_"
ROLES = ("reader", "admin")


def generate_key() -> str:
    """Return a new random key: the prefix followed by 43 URL-safe characters."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    """Return the SHA-256 hash of a key, as 64 hexadecimal characters.

    A fast hash is enough: a key is a long random string, not a password chosen by a person,
    so nobody can guess it from its hash.
    """
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
