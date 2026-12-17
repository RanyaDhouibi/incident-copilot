import json
from datetime import date
from pathlib import Path

from copilot.rag.ingestion.alerts import chunk_alerts
from copilot.rag.ingestion.changelog import chunk_changelog
from copilot.rag.ingestion.chunking import ChunkDraft, chunk_markdown
from copilot.rag.ingestion.metadata import (
    enrich_chunks,
    extract_error_codes,
    section_type,
    symptom_of,
)
from copilot.rag.ingestion.parsing import split_front_matter

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def corpus_chunks() -> list[ChunkDraft]:
    chunks: list[ChunkDraft] = []
    documents = sorted(CORPUS.glob("runbooks/*.md")) + sorted(CORPUS.glob("postmortems/*.md"))
    for path in documents:
        parsed = split_front_matter(path.read_text(encoding="utf-8"))
        chunks += enrich_chunks(chunk_markdown(parsed.body), parsed.meta)
    alerts = chunk_alerts((CORPUS / "alerts" / "alerts.yaml").read_text(encoding="utf-8"))
    chunks += enrich_chunks(alerts, {"doc_type": "alert"})
    log = split_front_matter((CORPUS / "changelog" / "CHANGELOG.md").read_text(encoding="utf-8"))
    chunks += enrich_chunks(chunk_changelog(log.body), log.meta)
    return chunks


def test_error_codes_are_unique_and_keep_their_order() -> None:
    text = "PAY-5021 and PAY-5034, again PAY-5021"
    assert extract_error_codes(text) == ["PAY-5021", "PAY-5034"]


def test_incident_identifiers_and_placeholders_are_not_error_codes() -> None:
    text = "See PM-2026-033 and SEV1, HTTP 429, PAY-xxxx"
    assert extract_error_codes(text) == []


def test_section_types_come_from_the_last_title() -> None:
    assert section_type("runbook", "R > Symptom: x > Mitigation") == "mitigation"
    assert section_type("runbook", "R > Dashboards and logs") == "dashboards"
    assert section_type("postmortem", "P > Timeline (UTC)") == "timeline"
    assert section_type("postmortem", "P > Root cause") == "root_cause"
    assert section_type("runbook", "R > Something else") == "other"
    assert section_type("alert", "Alerts > A1") == "alert"
    assert section_type("changelog", "Log > Entry") == "release"


def test_the_symptom_is_read_from_the_path() -> None:
    path = "R > Symptom: PAY-5034 Cardlink timeouts > Diagnosis"
    assert symptom_of(path) == "PAY-5034 Cardlink timeouts"
    assert symptom_of("R > Overview") is None


def test_enrichment_combines_document_section_and_text_metadata() -> None:
    draft = ChunkDraft(
        heading_path="R > Symptom: slow > Mitigation",
        content="Do not scale out while PAY-5021 is present.",
        position=3,
        meta={"severity": "SEV9"},
    )
    document = {
        "doc_type": "runbook",
        "service": "payments-api",
        "last_reviewed": date(2026, 10, 14),
        "title": "not copied",
        "severity": "SEV1",
    }
    enriched = enrich_chunks([draft], document)[0]
    assert enriched.meta == {
        "doc_type": "runbook",
        "service": "payments-api",
        "last_reviewed": "2026-10-14",
        "severity": "SEV9",
        "section_type": "mitigation",
        "symptom": "slow",
        "error_codes": ["PAY-5021"],
    }
    assert draft.meta == {"severity": "SEV9"}


def test_the_corpus_gives_119_chunks_each_with_a_service_and_a_document_type() -> None:
    chunks = corpus_chunks()
    assert len(chunks) == 119
    for chunk in chunks:
        assert chunk.meta.get("service"), chunk.heading_path
        assert chunk.meta.get("doc_type"), chunk.heading_path


def test_every_error_code_of_the_corpus_has_a_known_prefix() -> None:
    codes = {code for chunk in corpus_chunks() for code in chunk.meta["error_codes"]}
    assert {code.split("-")[0] for code in codes} == {"PAY", "PWK", "AUTH", "ORD", "SRCH", "NTF"}


def test_a_code_written_only_in_a_symptom_title_reaches_its_chunks() -> None:
    chunks = [
        chunk
        for chunk in corpus_chunks()
        if chunk.heading_path.endswith("Symptom: PAY-5034 Cardlink timeouts > Diagnosis")
    ]
    assert len(chunks) == 1
    assert chunks[0].meta["error_codes"] == ["PAY-5034"]
    assert chunks[0].meta["section_type"] == "diagnosis"
    assert chunks[0].meta["symptom"] == "PAY-5034 Cardlink timeouts"


def test_the_stale_runbooks_keep_their_review_date() -> None:
    stale = {
        chunk.meta["service"]
        for chunk in corpus_chunks()
        if chunk.meta["doc_type"] == "runbook" and chunk.meta["last_reviewed"] < "2026-01-01"
    }
    assert stale == {"search-service", "notification-service"}


def test_every_section_is_recognised_and_metadata_can_be_stored_as_json() -> None:
    for chunk in corpus_chunks():
        assert chunk.meta["section_type"] != "other", chunk.heading_path
        json.dumps(chunk.meta)
