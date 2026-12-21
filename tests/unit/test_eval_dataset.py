from pathlib import Path

import pytest

from copilot.evaluation.dataset import Expected, load_questions

VALID = """
questions:
  - id: q1
    category: error_code
    question: What does PAY-5021 mean?
    expected:
      - source: runbooks/payments-api.md
        section: "Symptom: elevated 5xx after a deploy > Diagnosis"
  - id: q2
    category: no_answer
    question: How do I fix slow recommendations?
    service: recommendation-service
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "questions.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_valid_file_is_loaded(tmp_path: Path) -> None:
    first, second = load_questions(write(tmp_path, VALID))
    assert first.answerable
    assert first.expected[0].source == "runbooks/payments-api.md"
    assert not second.answerable
    assert second.service == "recommendation-service"


def test_a_duplicate_id_is_rejected(tmp_path: Path) -> None:
    text = VALID.replace("id: q2", "id: q1")
    with pytest.raises(ValueError, match="duplicate"):
        load_questions(write(tmp_path, text))


def test_an_unknown_category_is_rejected(tmp_path: Path) -> None:
    text = VALID.replace("category: error_code", "category: nonsense")
    with pytest.raises(ValueError, match="unknown category"):
        load_questions(write(tmp_path, text))


def test_a_no_answer_question_cannot_expect_a_chunk(tmp_path: Path) -> None:
    text = VALID.replace(
        "service: recommendation-service",
        "expected:\n      - source: a.md\n        section: B",
    )
    with pytest.raises(ValueError, match="no_answer"):
        load_questions(write(tmp_path, text))


def test_an_answerable_question_needs_an_expected_chunk(tmp_path: Path) -> None:
    text = """
questions:
  - id: q1
    category: symptom
    question: Something is slow
"""
    with pytest.raises(ValueError, match="at least one"):
        load_questions(write(tmp_path, text))


def test_an_empty_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="questions"):
        load_questions(write(tmp_path, "questions: []"))


def test_a_section_matches_the_end_of_the_heading_path_only_on_a_boundary() -> None:
    expected = Expected(source="runbooks/a.md", section="Symptom: x > Diagnosis")
    assert expected.matches("runbooks/a.md", "Runbook: a > Symptom: x > Diagnosis")
    assert expected.matches("runbooks/a.md", "Symptom: x > Diagnosis")
    assert not expected.matches("runbooks/a.md", "Runbook: a > Symptom: x > Pre-Diagnosis")
    assert not expected.matches("runbooks/b.md", "Runbook: a > Symptom: x > Diagnosis")
