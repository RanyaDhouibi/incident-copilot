from pathlib import Path

from copilot.rag.ingestion.chunking import chunk_markdown
from copilot.rag.ingestion.parsing import split_front_matter

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def corpus_documents() -> list[Path]:
    return sorted(CORPUS.glob("runbooks/*.md")) + sorted(CORPUS.glob("postmortems/*.md"))


def body_of(path: Path) -> str:
    return split_front_matter(path.read_text(encoding="utf-8")).body


def text_lines(text: str) -> list[str]:
    stripped = (line.strip() for line in text.splitlines())
    return [line for line in stripped if line and not line.startswith("#")]


def test_one_chunk_per_heading_with_text_and_paths_follow_the_hierarchy() -> None:
    body = (
        "# Runbook: svc\n\n"
        "## Overview\nIntro text.\n\n"
        "## Symptom: slow\n"
        "### Diagnosis\n1. Check A.\n\n"
        "### Mitigation\n1. Do B.\n\n"
        "## Escalation\nPage the team.\n"
    )
    chunks = chunk_markdown(body)
    assert [chunk.heading_path for chunk in chunks] == [
        "Runbook: svc > Overview",
        "Runbook: svc > Symptom: slow > Diagnosis",
        "Runbook: svc > Symptom: slow > Mitigation",
        "Runbook: svc > Escalation",
    ]
    assert [chunk.position for chunk in chunks] == [0, 1, 2, 3]
    assert chunks[0].content == "Intro text."


def test_a_parent_heading_keeps_its_own_introduction() -> None:
    chunks = chunk_markdown("# T\n## Section\nIntro of the section.\n### Sub\nDetail.\n")
    assert [(chunk.heading_path, chunk.content) for chunk in chunks] == [
        ("T > Section", "Intro of the section."),
        ("T > Section > Sub", "Detail."),
    ]


def test_headings_inside_code_fences_are_ignored() -> None:
    chunks = chunk_markdown("# T\n## Run\n```bash\n# not a heading\nls\n```\nAfter.\n")
    assert len(chunks) == 1
    assert chunks[0].heading_path == "T > Run"
    assert "# not a heading" in chunks[0].content
    assert "After." in chunks[0].content


def test_text_before_the_first_heading_is_kept() -> None:
    chunks = chunk_markdown("Some intro.\n# T\n## A\ntext\n")
    assert chunks[0].heading_path == "(introduction)"
    assert chunks[0].content == "Some intro."
    assert chunks[1].heading_path == "T > A"


def test_headings_without_text_give_no_chunk() -> None:
    chunks = chunk_markdown("# T\n## Empty\n## Full\ntext\n")
    assert [chunk.heading_path for chunk in chunks] == ["T > Full"]


def test_the_corpus_gives_the_expected_number_of_chunks() -> None:
    counts = {path.stem: len(chunk_markdown(body_of(path))) for path in corpus_documents()}
    assert sum(counts.values()) == 88
    assert counts["payments-api"] == 9
    assert counts["search-service"] == 7


def test_heading_paths_are_unique_and_positions_are_sequential() -> None:
    for path in corpus_documents():
        chunks = chunk_markdown(body_of(path))
        paths = [chunk.heading_path for chunk in chunks]
        assert len(paths) == len(set(paths)), path.name
        assert [chunk.position for chunk in chunks] == list(range(len(chunks))), path.name


def test_no_text_is_lost_by_chunking() -> None:
    for path in corpus_documents():
        body = body_of(path)
        kept = [line for chunk in chunk_markdown(body) for line in text_lines(chunk.content)]
        assert kept == text_lines(body), path.name


def test_numbered_steps_stay_together_with_their_warning() -> None:
    body = body_of(CORPUS / "runbooks" / "payments-api.md")
    chunks = {chunk.heading_path: chunk for chunk in chunk_markdown(body)}
    key = "Runbook: payments-api > Symptom: elevated 5xx after a deploy > Mitigation"
    content = chunks[key].content
    assert "roll back" in content
    assert "Do not scale out" in content
    assert "4. If the rollback does not help" in content
