from pathlib import Path

import pytest

from copilot.rag.ingestion.alerts import chunk_alerts
from copilot.rag.ingestion.changelog import chunk_changelog
from copilot.rag.ingestion.parsing import ParseError, split_front_matter
from copilot.rag.ingestion.registry import ServiceSpec, parse_services

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"

ALERTS = """alerts:
  - name: A1
    service: payments-api
    severity: SEV1
    expr: 'up == 0'
    for: 5m
    summary: down
    description: The service is down.
    runbook: runbooks/payments-api.md
    error_codes: [PAY-1, PAY-2]
  - name: A2
    service: recommendation-service
    severity: SEV3
    expr: 'x > 1'
    summary: slow
    description: Slow.
    runbook: null
    error_codes: []
"""

CHANGELOG = (
    "# Release changelog\n\n"
    "## 2026-11-26 payments-api v2.14.1\n- Fix: x.\n- Change: y.\n\n"
    "## 2026-03-12 search-service v5.0.0\n- Remove: z.\n"
)


def test_an_alert_becomes_one_readable_chunk() -> None:
    chunks = chunk_alerts(ALERTS)
    assert [chunk.heading_path for chunk in chunks] == ["Alerts > A1", "Alerts > A2"]
    assert chunks[0].meta == {
        "service": "payments-api",
        "severity": "SEV1",
        "alert_name": "A1",
        "runbook": "runbooks/payments-api.md",
    }
    assert "Condition: up == 0 for 5m" in chunks[0].content
    assert "Error codes: PAY-1, PAY-2" in chunks[0].content


def test_an_alert_without_a_runbook_says_so() -> None:
    chunk = chunk_alerts(ALERTS)[1]
    assert chunk.content.endswith("Runbook: none")
    assert "Error codes" not in chunk.content
    assert chunk.meta["runbook"] is None


def test_an_incomplete_alerts_file_is_rejected() -> None:
    with pytest.raises(ParseError, match="missing"):
        chunk_alerts("alerts:\n  - name: A\n    service: s\n")
    with pytest.raises(ParseError, match="'alerts' list"):
        chunk_alerts("other: 1\n")


def test_a_changelog_entry_carries_its_service_version_and_date() -> None:
    chunks = chunk_changelog(CHANGELOG)
    assert len(chunks) == 2
    assert chunks[0].meta == {
        "service": "payments-api",
        "version": "2.14.1",
        "release_date": "2026-11-26",
    }
    assert chunks[0].content.startswith("Release payments-api v2.14.1 (2026-11-26)\n- Fix: x.")


def test_a_changelog_title_that_is_not_a_release_is_rejected() -> None:
    with pytest.raises(ParseError, match="unexpected"):
        chunk_changelog("# T\n## Not a release\n- x\n")
    with pytest.raises(ParseError, match="invalid date"):
        chunk_changelog("# T\n## 2026-13-45 svc v1\n- x\n")


def test_the_service_registry_is_read() -> None:
    specs = parse_services("services:\n  - name: a\n    team: t\n    tier: 1\n")
    assert specs == [ServiceSpec(name="a", team="t")]
    with pytest.raises(ParseError, match="invalid service"):
        parse_services("services:\n  - name: a\n")


def test_the_corpus_alerts_give_17_chunks_and_two_have_no_runbook() -> None:
    chunks = chunk_alerts((CORPUS / "alerts" / "alerts.yaml").read_text(encoding="utf-8"))
    assert len(chunks) == 17
    assert [chunk.position for chunk in chunks] == list(range(17))
    names = [chunk.meta["alert_name"] for chunk in chunks if chunk.meta["runbook"] is None]
    assert sorted(names) == ["RecommendationLatencyHigh", "RecommendationModelStale"]


def test_the_corpus_changelog_gives_14_chunks() -> None:
    text = (CORPUS / "changelog" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert len(chunk_changelog(split_front_matter(text).body)) == 14


def test_every_service_named_in_alerts_and_changelog_is_in_the_registry() -> None:
    registry = parse_services((CORPUS / "services.yaml").read_text(encoding="utf-8"))
    known = {spec.name for spec in registry}
    assert len(registry) == 7
    alerts = chunk_alerts((CORPUS / "alerts" / "alerts.yaml").read_text(encoding="utf-8"))
    log_text = (CORPUS / "changelog" / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = chunk_changelog(split_front_matter(log_text).body)
    assert {chunk.meta["service"] for chunk in alerts} <= known
    assert {chunk.meta["service"] for chunk in entries} <= known
