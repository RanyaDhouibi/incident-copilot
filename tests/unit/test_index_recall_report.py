import pytest

from copilot.db.models import Chunk
from copilot.evaluation.dataset import Expected
from copilot.evaluation.index_recall import (
    QuestionRecall,
    RecallReport,
    format_recall_report,
    is_expected_lost,
    keep_index,
    share_found,
)
from copilot.repositories.chunks import SimilarChunk

EXPECTED = Expected(source="runbooks/a.md", section="Fix")


def item(
    chunk_id: int, path: str = "runbooks/a.md", heading: str = "Runbook > Fix"
) -> SimilarChunk:
    chunk = Chunk(id=chunk_id, heading_path=heading, content="Restart the pod.")
    return SimilarChunk(chunk=chunk, source_path=path, score=0.5)


def result(
    overlap: float = 1.0, returned: int = 119, lost: bool = False, question_id: str = "q01"
) -> QuestionRecall:
    return QuestionRecall(question_id, "symptom", overlap, returned, lost)


def report(*results: QuestionRecall, total: int = 119) -> RecallReport:
    return RecallReport(total_chunks=total, k=20, results=tuple(results))


def test_overlap_is_the_share_of_the_exact_chunks_that_were_found() -> None:
    assert share_found([1, 2, 3, 4], [1, 2, 9]) == pytest.approx(0.5)
    assert share_found([1, 2], [2, 1]) == 1.0


def test_overlap_is_one_when_the_exact_read_is_empty() -> None:
    assert share_found([], [1, 2]) == 1.0


def test_an_expected_chunk_in_the_exact_top_but_not_in_the_index_top_is_lost() -> None:
    assert is_expected_lost((EXPECTED,), [item(1)], [item(2, path="runbooks/b.md")])


def test_an_expected_chunk_found_by_both_is_not_lost() -> None:
    assert not is_expected_lost((EXPECTED,), [item(1)], [item(1)])


def test_an_expected_chunk_missing_from_the_exact_top_is_not_counted() -> None:
    other = item(2, path="runbooks/b.md")
    assert not is_expected_lost((EXPECTED,), [other], [other])


def test_a_question_without_expected_chunk_cannot_lose_one() -> None:
    assert not is_expected_lost((), [item(1)], [])


def test_the_report_measures_overlap_completeness_and_loss() -> None:
    measured = report(result(1.0), result(0.5, returned=100, lost=True))
    assert measured.mean_overlap == pytest.approx(0.75)
    assert measured.min_overlap == pytest.approx(0.5)
    assert measured.incomplete_count == 1
    assert measured.lost_count == 1


def test_a_perfect_report_keeps_the_index() -> None:
    assert keep_index(report(result(), result(question_id="q02")))


def test_a_lost_chunk_rejects_the_index() -> None:
    assert not keep_index(report(result(), result(lost=True, question_id="q02")))


def test_a_low_mean_overlap_rejects_the_index() -> None:
    assert not keep_index(report(result(0.98)))


def test_one_incomplete_question_is_tolerated_and_two_are_not() -> None:
    assert keep_index(report(result(returned=116), result(question_id="q02")))
    assert not keep_index(report(result(returned=116), result(returned=116, question_id="q02")))


def test_the_text_of_a_perfect_report() -> None:
    text = format_recall_report(report(result(), result(question_id="q02")))
    assert "Predictions right: 4 of 4" in text
    assert "Verdict: KEEP" in text
    assert "Questions where the index differs" not in text


def test_the_text_of_a_bad_report() -> None:
    text = format_recall_report(report(result(0.5, returned=100, lost=True, question_id="q07")))
    assert "q07" in text
    assert "Predictions right: 0 of 4" in text
    assert "Verdict: REJECT" in text
