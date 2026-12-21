from collections.abc import Mapping
from typing import Any


def embedding_text(heading_path: str, content: str, meta: Mapping[str, Any] | None = None) -> str:
    """The text sent to the embedding model for one chunk.

    It is the service and the document type when known, then the title path, then the content.
    The title path gives context that the content alone lacks ("Mitigation" means little
    without the symptom above it). Measured in E4 on 42 questions: without the title path the
    recall drops from 0.78 to 0.63, and with the service and document type it rises to 0.87.
    """
    text = f"{heading_path}\n{content}"
    if meta:
        prefix = f"{meta.get('service') or ''} {meta.get('doc_type') or ''}".strip()
        if prefix:
            return f"{prefix}\n{text}"
    return text
