from datetime import date
from pathlib import Path

import pytest

from copilot.rag.ingestion.documents import build_document
from copilot.rag.ingestion.parsing import ParseError

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"

RUNBOOK = "---\ndoc_type: runbook\nservice: svc\nlast_reviewed: 2026-01-01\n---\n# T\n## A\ntext\n"


def read(relative_path: str) -> str:
    return (CORPUS / relative_path).read_text(encoding="utf-8")


def test_a_runbook_is_ready_to_be_stored() -> None:
    document = build_document("runbooks/payments-api.md", read("runbooks/payments-api.md"))
    assert document.doc_type == "runbook"
    assert document.service == "payments-api"
    assert document.last_reviewed == date(2026, 10, 14)
    assert len(document.chunks) == 9
    assert len(document.content_hash) == 64


def test_the_alerts_file_has_no_service_and_no_review_date() -> None:
    document = build_document("alerts/alerts.yaml", read("alerts/alerts.yaml"))
    assert document.doc_type == "alert"
    assert document.service is None
    assert document.last_reviewed is None
    assert len(document.chunks) == 17


def test_the_changelog_covers_several_services() -> None:
    document = build_document("changelog/CHANGELOG.md", read("changelog/CHANGELOG.md"))
    assert document.doc_type == "changelog"
    assert document.service is None
    assert document.last_reviewed == date(2026, 11, 30)
    assert len(document.chunks) == 14


def test_the_same_text_gives_the_same_hash_and_another_text_does_not() -> None:
    first = build_document("runbooks/x.md", RUNBOOK)
    again = build_document("runbooks/x.md", RUNBOOK)
    changed = build_document("runbooks/x.md", RUNBOOK + "More text.\n")
    assert first.content_hash == again.content_hash
    assert first.content_hash != changed.content_hash


def test_a_document_in_the_wrong_folder_is_rejected() -> None:
    with pytest.raises(ParseError, match="doc_type must be 'postmortem'"):
        build_document("postmortems/x.md", RUNBOOK)


def test_an_unknown_folder_is_rejected() -> None:
    with pytest.raises(ParseError, match="unsupported"):
        build_document("notes/x.md", RUNBOOK)


def test_a_runbook_without_service_or_review_date_is_rejected() -> None:
    with pytest.raises(ParseError, match="service is required"):
        build_document("runbooks/x.md", RUNBOOK.replace("service: svc\n", ""))
    with pytest.raises(ParseError, match="last_reviewed must be a date"):
        build_document("runbooks/x.md", RUNBOOK.replace("2026-01-01", "soon"))


def test_the_error_message_names_the_file() -> None:
    with pytest.raises(ParseError, match=r"runbooks/x\.md"):
        build_document("runbooks/x.md", "# no front matter\n")
