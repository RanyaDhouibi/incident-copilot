"""Finds past incidents that look like what an engineer describes."""

from collections.abc import Sequence
from dataclasses import dataclass

from copilot.services.search import SearchHit, SearchService

# Chunks looked at to find distinct incidents: several chunks of one postmortem can rank high.
SIMILAR_POOL = 30
HEADING_SEPARATOR = " > "


@dataclass(frozen=True)
class SimilarIncident:
    incident_id: str | None
    title: str
    service: str | None
    severity: str | None
    incident_date: str | None
    source_path: str
    matched_section: str
    matched_text: str
    score: float


def group_by_incident(hits: Sequence[SearchHit], limit: int) -> list[SimilarIncident]:
    """One result per document: its best-ranked chunk. The order of the hits is kept."""
    incidents: list[SimilarIncident] = []
    seen: set[str] = set()
    for hit in hits:
        if hit.source_path in seen:
            continue
        seen.add(hit.source_path)
        parts = hit.heading_path.split(HEADING_SEPARATOR)
        incidents.append(
            SimilarIncident(
                incident_id=hit.meta.get("incident_id"),
                title=parts[0],
                service=hit.meta.get("service"),
                severity=hit.meta.get("severity"),
                incident_date=hit.meta.get("incident_date"),
                source_path=hit.source_path,
                matched_section=parts[-1],
                matched_text=hit.content,
                score=hit.score,
            )
        )
        if len(incidents) == limit:
            break
    return incidents


def find_similar_incidents(
    search: SearchService, query: str, limit: int = 3, service: str | None = None
) -> list[SimilarIncident]:
    """The postmortems closest to the description, one per incident."""
    hits = search.search(query, SIMILAR_POOL, service, doc_type="postmortem")
    return group_by_incident(hits, limit)
