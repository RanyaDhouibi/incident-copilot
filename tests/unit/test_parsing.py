from datetime import date
from pathlib import Path

import pytest

from copilot.rag.ingestion.hashing import content_hash
from copilot.rag.ingestion.parsing import ParseError, split_front_matter

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def test_front_matter_is_split_from_the_body() -> None:
    parsed = split_front_matter("---\ntitle: Runbook\nservice: payments-api\n---\n# Body\n")
    assert parsed.meta == {"title": "Runbook", "service": "payments-api"}
    assert parsed.body == "# Body\n"


def test_dates_are_parsed_as_dates() -> None:
    parsed = split_front_matter("---\nlast_reviewed: 2026-10-14\n---\nbody\n")
    assert parsed.meta["last_reviewed"] == date(2026, 10, 14)


def test_missing_front_matter_is_rejected() -> None:
    with pytest.raises(ParseError, match="missing"):
        split_front_matter("# Just a title\n")


def test_unclosed_front_matter_is_rejected() -> None:
    with pytest.raises(ParseError, match="not closed"):
        split_front_matter("---\ntitle: Runbook\n# never closed\n")


def test_front_matter_must_be_a_mapping() -> None:
    with pytest.raises(ParseError, match="mapping"):
        split_front_matter("---\n- one\n- two\n---\nbody\n")


def test_a_horizontal_rule_in_the_body_is_kept() -> None:
    parsed = split_front_matter("---\ntitle: T\n---\nintro\n---\nafter the rule\n")
    assert parsed.body == "intro\n---\nafter the rule\n"


def test_hash_is_a_64_character_hexadecimal_string() -> None:
    digest = content_hash("hello")
    assert len(digest) == 64
    assert int(digest, 16) >= 0


def test_hash_ignores_line_endings() -> None:
    assert content_hash("a\nb\n") == content_hash("a\r\nb\r\n")


def test_hash_changes_when_the_content_changes() -> None:
    assert content_hash("a\nb\n") != content_hash("a\nc\n")


def test_every_markdown_file_of_the_corpus_can_be_parsed() -> None:
    files = (
        sorted(CORPUS.glob("runbooks/*.md"))
        + sorted(CORPUS.glob("postmortems/*.md"))
        + [CORPUS / "changelog" / "CHANGELOG.md"]
    )
    assert len(files) == 13
    for path in files:
        parsed = split_front_matter(path.read_text(encoding="utf-8"))
        assert parsed.body.strip(), path.name
        assert "doc_type" in parsed.meta, path.name
