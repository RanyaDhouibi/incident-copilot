from copilot.services.incidents import group_by_incident
from copilot.services.search import SearchHit

TITLE = "Postmortem PM-2026-031: payments-api database pool exhausted during a flash sale"


def make_hit(
    path: str, section: str, meta: dict[str, str] | None = None, score: float = 0.5
) -> SearchHit:
    return SearchHit(
        chunk_id=1,
        source_path=path,
        heading_path=f"{TITLE} > {section}",
        content=f"text of {section}",
        score=score,
        meta=meta or {},
    )


def test_one_result_per_document_keeping_the_best_chunk_and_the_order() -> None:
    hits = [
        make_hit("postmortems/a.md", "Summary"),
        make_hit("postmortems/b.md", "Impact"),
        make_hit("postmortems/a.md", "Root cause"),
        make_hit("postmortems/c.md", "Resolution"),
    ]
    incidents = group_by_incident(hits, 5)
    assert [item.source_path for item in incidents] == [
        "postmortems/a.md",
        "postmortems/b.md",
        "postmortems/c.md",
    ]
    assert incidents[0].matched_section == "Summary"


def test_the_limit_is_respected() -> None:
    hits = [make_hit(f"postmortems/{name}.md", "Summary") for name in "abcd"]
    assert len(group_by_incident(hits, 2)) == 2


def test_the_fields_come_from_the_heading_and_the_metadata() -> None:
    meta = {
        "incident_id": "PM-2026-031",
        "service": "payments-api",
        "severity": "SEV1",
        "incident_date": "2026-11-09",
    }
    incident = group_by_incident([make_hit("postmortems/a.md", "Impact", meta, 0.8)], 3)[0]
    assert incident.incident_id == "PM-2026-031"
    assert incident.title == TITLE
    assert incident.service == "payments-api"
    assert incident.severity == "SEV1"
    assert incident.incident_date == "2026-11-09"
    assert incident.matched_section == "Impact"
    assert incident.matched_text == "text of Impact"
    assert incident.score == 0.8


def test_missing_metadata_gives_none() -> None:
    incident = group_by_incident([make_hit("postmortems/a.md", "Summary")], 3)[0]
    assert incident.incident_id is None
    assert incident.service is None
    assert incident.severity is None
    assert incident.incident_date is None


def test_no_hits_give_no_incident() -> None:
    assert group_by_incident([], 3) == []
