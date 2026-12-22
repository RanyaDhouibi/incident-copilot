import pytest

from copilot.cli import print_answer
from copilot.services.answering import ABSTENTION_MESSAGE, Answer
from copilot.services.citations import verify_answer
from copilot.services.search import SearchHit


def make_hit(warning: str | None = None) -> SearchHit:
    return SearchHit(
        chunk_id=1,
        source_path="runbooks/payments-api.md",
        heading_path="Payments API > Restart",
        content="Restart the pod.",
        score=0.5,
        meta={},
        warning=warning,
    )


def make_answer(text: str, hit: SearchHit | None = None) -> Answer:
    return Answer(
        question="What now?",
        text=text,
        abstained=False,
        reason=None,
        sources=(hit or make_hit(),),
        best_score=4.2,
        check=verify_answer(text, 1),
        prompt_tokens=10,
        completion_tokens=5,
    )


def test_weak_evidence_is_explained(capsys: pytest.CaptureFixture[str]) -> None:
    answer = Answer(
        question="What now?",
        text=ABSTENTION_MESSAGE,
        abstained=True,
        reason="weak_evidence",
        sources=(make_hit(),),
        best_score=-3.0,
        check=None,
        prompt_tokens=0,
        completion_tokens=0,
    )
    print_answer(answer, -1.0, "mock")
    out = capsys.readouterr().out
    assert "weak evidence, the model was not called" in out
    assert "[1] Payments API > Restart" in out
    assert "Tokens: prompt 0, completion 0" in out
    assert "\nAnswer:" not in out


def test_valid_answer_and_mock_notice(capsys: pytest.CaptureFixture[str]) -> None:
    print_answer(make_answer("Restart the payments pod now [1]."), -1.0, "mock")
    out = capsys.readouterr().out
    assert "Citations: all valid." in out
    assert "Mock model" in out
    assert "best reranker score 4.20 (threshold -1.00)" in out


def test_invalid_number_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    print_answer(make_answer("Restart the payments pod now [9]."), -1.0, "real")
    out = capsys.readouterr().out
    assert "invalid numbers [9]" in out
    assert "Mock model" not in out


def test_answer_without_citation_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    print_answer(make_answer("Mock answer."), -1.0, "mock")
    assert "the answer cites no source" in capsys.readouterr().out


def test_stale_warning_is_shown(capsys: pytest.CaptureFixture[str]) -> None:
    hit = make_hit(warning="Runbook last reviewed 2026-01-01.")
    print_answer(make_answer("Restart the payments pod now [1].", hit), -1.0, "real")
    assert "! Runbook last reviewed 2026-01-01." in capsys.readouterr().out
