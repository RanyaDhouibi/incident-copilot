from dataclasses import dataclass
from datetime import date

from copilot.rag.ingestion.alerts import chunk_alerts
from copilot.rag.ingestion.changelog import chunk_changelog
from copilot.rag.ingestion.chunking import ChunkDraft, chunk_markdown
from copilot.rag.ingestion.hashing import content_hash
from copilot.rag.ingestion.metadata import enrich_chunks
from copilot.rag.ingestion.parsing import ParseError, split_front_matter

DOC_TYPE_BY_FOLDER = {
    "runbooks": "runbook",
    "postmortems": "postmortem",
    "alerts": "alert",
    "changelog": "changelog",
}


@dataclass(frozen=True)
class SourceDocument:
    """A source file, read and cut into chunks, ready to be stored."""

    source_path: str
    doc_type: str
    service: str | None
    last_reviewed: date | None
    content_hash: str
    chunks: list[ChunkDraft]


def build_document(source_path: str, text: str) -> SourceDocument:
    """Turn the text of a source file into a SourceDocument.

    The first folder of the path (for example "runbooks") decides how the file
    is read. Any problem is reported as a ParseError that names the file.
    """
    try:
        return _build(source_path, text)
    except ParseError as exc:
        raise ParseError(f"{source_path}: {exc}") from exc


def _build(source_path: str, text: str) -> SourceDocument:
    folder = source_path.split("/")[0]
    doc_type = DOC_TYPE_BY_FOLDER.get(folder)
    if doc_type is None:
        raise ParseError("unsupported source folder")
    digest = content_hash(text)

    if doc_type == "alert":
        chunks = enrich_chunks(chunk_alerts(text), {"doc_type": "alert"})
        return SourceDocument(source_path, doc_type, None, None, digest, chunks)

    parsed = split_front_matter(text)
    found = parsed.meta.get("doc_type")
    if found != doc_type:
        raise ParseError(f"doc_type must be {doc_type!r}, found {found!r}")
    last_reviewed = parsed.meta.get("last_reviewed")
    if not isinstance(last_reviewed, date):
        raise ParseError("last_reviewed must be a date")

    service: str | None = None
    if doc_type == "changelog":
        chunks = chunk_changelog(parsed.body)
    else:
        service = parsed.meta.get("service")
        if not isinstance(service, str) or not service:
            raise ParseError("service is required")
        chunks = chunk_markdown(parsed.body)
    return SourceDocument(
        source_path=source_path,
        doc_type=doc_type,
        service=service,
        last_reviewed=last_reviewed,
        content_hash=digest,
        chunks=enrich_chunks(chunks, parsed.meta),
    )
