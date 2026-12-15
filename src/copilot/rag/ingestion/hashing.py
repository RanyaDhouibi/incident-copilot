import hashlib


def content_hash(text: str) -> str:
    """SHA-256 of a text, independent of the line-ending style (LF or CRLF)."""
    normalized = text.replace("\r\n", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
