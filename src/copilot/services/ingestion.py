from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path

from sqlalchemy.orm import Session

from copilot.rag.ingestion.documents import build_document
from copilot.rag.ingestion.parsing import ParseError
from copilot.rag.ingestion.registry import parse_services
from copilot.repositories.chunks import ChunkRepository, NewChunk
from copilot.repositories.documents import DocumentRepository
from copilot.repositories.services import ServiceRepository

NEW = "new"
UPDATED = "updated"
UNCHANGED = "unchanged"
RESTORED = "restored"

SOURCE_PATTERNS = ("runbooks/*.md", "postmortems/*.md", "alerts/*.yaml", "changelog/*.md")


@dataclass
class IngestionReport:
    """What happened to each source file during one ingestion run."""

    outcomes: dict[str, str] = field(default_factory=dict)

    def count(self, status: str) -> int:
        return sum(1 for outcome in self.outcomes.values() if outcome == status)


def discover_sources(corpus_dir: Path) -> list[str]:
    """Relative paths of the source files, in a stable order."""
    found: list[str] = []
    for pattern in SOURCE_PATTERNS:
        matches = (path.relative_to(corpus_dir).as_posix() for path in corpus_dir.glob(pattern))
        found += sorted(matches)
    return found


class IngestionService:
    """Reads a corpus folder and stores it in the database.

    The service never commits. The caller owns the transaction, so a whole run
    is either stored or not stored at all.
    """

    def __init__(self, session: Session) -> None:
        self.services = ServiceRepository(session)
        self.documents = DocumentRepository(session)
        self.chunks = ChunkRepository(session)

    def ingest_corpus(self, corpus_dir: Path) -> IngestionReport:
        registry = parse_services((corpus_dir / "services.yaml").read_text(encoding="utf-8"))
        for spec in registry:
            self.services.get_or_create(spec.name, spec.team)

        report = IngestionReport()
        for source_path in discover_sources(corpus_dir):
            text = (corpus_dir / source_path).read_text(encoding="utf-8")
            report.outcomes[source_path] = self.ingest_document(source_path, text)
        return report

    def ingest_document(self, source_path: str, text: str) -> str:
        source = build_document(source_path, text)
        service_id = self._service_id(source.service, source_path)

        existed = self.documents.get_by_source_path(source_path) is not None
        document = self.documents.get_or_create(source_path, source.doc_type, service_id)
        previous = self.documents.get_current_version(document.id)
        version, created = self.documents.add_version(
            document.id, source.content_hash, _midnight_utc(source.last_reviewed)
        )

        if created:
            self.chunks.add_many(
                version.id,
                [
                    NewChunk(
                        heading_path=draft.heading_path,
                        content=draft.content,
                        position=draft.position,
                        meta=draft.meta,
                    )
                    for draft in source.chunks
                ],
            )
            return UPDATED if existed else NEW
        if previous is not None and previous.id == version.id:
            return UNCHANGED
        return RESTORED

    def _service_id(self, name: str | None, source_path: str) -> int | None:
        if name is None:
            return None
        service = self.services.get_by_name(name)
        if service is None:
            raise ParseError(f"{source_path}: service {name!r} is not in the registry")
        return service.id


def _midnight_utc(day: date | None) -> datetime | None:
    return None if day is None else datetime.combine(day, time.min, tzinfo=UTC)
