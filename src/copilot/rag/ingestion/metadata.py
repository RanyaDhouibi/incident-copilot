import re
from dataclasses import replace
from datetime import date
from typing import Any

from copilot.rag.ingestion.chunking import PATH_SEPARATOR, ChunkDraft

# Two to five capital letters, a dash, three or four digits (PAY-5021, AUTH-4012).
# The lookahead rejects incident identifiers such as PM-2026-031.
ERROR_CODE = re.compile(r"\b[A-Z]{2,5}-\d{3,4}\b(?!-\d)")
SYMPTOM_PREFIX = "Symptom: "

# Front matter keys that are copied onto every chunk of a document.
DOCUMENT_KEYS = (
    "doc_type",
    "service",
    "owner_team",
    "max_severity",
    "severity",
    "incident_id",
    "incident_date",
    "last_reviewed",
)

# Beginning of a section title -> section type.
SECTION_TYPES = {
    "overview": "overview",
    "dashboards and logs": "dashboards",
    "diagnosis": "diagnosis",
    "mitigation": "mitigation",
    "escalation": "escalation",
    "summary": "summary",
    "impact": "impact",
    "timeline": "timeline",
    "root cause": "root_cause",
    "resolution": "resolution",
    "action items": "action_items",
}


def extract_error_codes(text: str) -> list[str]:
    """Error codes found in a text, without duplicates, in order of appearance."""
    return list(dict.fromkeys(ERROR_CODE.findall(text)))


def section_type(doc_type: str | None, heading_path: str) -> str:
    if doc_type == "alert":
        return "alert"
    if doc_type == "changelog":
        return "release"
    title = heading_path.split(PATH_SEPARATOR)[-1].lower()
    for prefix, name in SECTION_TYPES.items():
        if title.startswith(prefix):
            return name
    return "other"


def symptom_of(heading_path: str) -> str | None:
    for part in heading_path.split(PATH_SEPARATOR):
        if part.startswith(SYMPTOM_PREFIX):
            return part[len(SYMPTOM_PREFIX) :]
    return None


def enrich_chunks(drafts: list[ChunkDraft], document_meta: dict[str, Any]) -> list[ChunkDraft]:
    """Return new chunks whose metadata combines the document, the section and the text.

    Metadata set by the chunker itself (for example the service of an alert) wins
    over the values computed here.
    """
    shared = {key: _json_value(document_meta[key]) for key in DOCUMENT_KEYS if key in document_meta}
    enriched: list[ChunkDraft] = []
    for draft in drafts:
        meta: dict[str, Any] = dict(shared)
        meta["section_type"] = section_type(shared.get("doc_type"), draft.heading_path)
        symptom = symptom_of(draft.heading_path)
        if symptom is not None:
            meta["symptom"] = symptom
        meta["error_codes"] = extract_error_codes(f"{draft.heading_path}\n{draft.content}")
        meta.update(draft.meta)
        enriched.append(replace(draft, meta=meta))
    return enriched


def _json_value(value: Any) -> Any:
    return value.isoformat() if isinstance(value, date) else value
