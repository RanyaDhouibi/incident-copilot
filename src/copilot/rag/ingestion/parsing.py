from dataclasses import dataclass
from typing import Any

import yaml

FRONT_MATTER_DELIMITER = "---\n"


class ParseError(ValueError):
    """Raised when a document does not have the expected format."""


@dataclass(frozen=True)
class ParsedDocument:
    meta: dict[str, Any]
    body: str


def split_front_matter(text: str) -> ParsedDocument:
    """Split a Markdown file into its YAML front matter and its body."""
    if not text.startswith(FRONT_MATTER_DELIMITER):
        raise ParseError("missing front matter")
    parts = text.split(FRONT_MATTER_DELIMITER, 2)
    if len(parts) < 3:
        raise ParseError("front matter is not closed")
    meta = yaml.safe_load(parts[1]) or {}
    if not isinstance(meta, dict):
        raise ParseError("front matter must be a mapping")
    return ParsedDocument(meta=meta, body=parts[2])
