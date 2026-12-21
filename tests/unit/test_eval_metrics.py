import pytest

from copilot.evaluation.dataset import Expected
from copilot.evaluation.metrics import score_question, summarize

A = Expected(source="a.md", section="S1")
B = Expected(source="b.md", section="S2")
HIT_A = ("a.md", "Doc A > S1")
HIT_B = ("b.md", "Doc B > S2")
OTHER_1 = ("c.md", "Doc C > S3")
OTHER_2 = ("d.md", "Doc D > S4")


def test_worked_example_with_k_3() -> None:
    score = score_question([A, B], [OTHER_1, HIT_A, OTHER_2, HIT_B], k=3)
    assert score.recall == 0.5
    assert score.precision == pytest.approx(1 / 3)
    assert score.reciprocal_rank == 0.5
    assert score.first_rank == 2


def test_a_larger_k_finds_the_second_answer_too() -> None:
    score = score_question([A, B], [OTHER_1, HIT_A, OTHER_2, HIT_B], k=4)
    assert score.recall == 1.0
    assert score.precision == 0.5
    assert score.reciprocal_rank == 0.5


def test_nothing_found_scores_zero() -> None:
    score = score_question([A], [OTHER_1, OTHER_2], k=5)
    assert (score.recall, score.precision, score.reciprocal_rank) == (0.0, 0.0, 0.0)
    assert score.first_rank is None


def test_the_best_rank_gives_a_reciprocal_rank_of_one() -> None:
    assert score_question([A], [HIT_A, OTHER_1], k=2).reciprocal_rank == 1.0


def test_an_expected_chunk_is_counted_once_in_the_recall() -> None:
    score = score_question([A, B], [HIT_A, HIT_A], k=2)
    assert score.recall == 0.5
    assert score.precision == 1.0


def test_a_relevant_chunk_beyond_k_is_ignored() -> None:
    score = score_question([A], [OTHER_1, OTHER_2, HIT_A], k=2)
    assert score.recall == 0.0
    assert score.first_rank is None


def test_invalid_inputs_are_rejected() -> None:
    with pytest.raises(ValueError, match="k must"):
        score_question([A], [HIT_A], k=0)
    with pytest.raises(ValueError, match="at least one expected"):
        score_question([], [HIT_A], k=3)
    with pytest.raises(ValueError, match="nothing to summarize"):
        summarize([])


def test_summary_averages_the_questions() -> None:
    first = score_question([A], [HIT_A], k=3)  # one result, relevant: recall 1, rr 1, precision 1
    second = score_question([A], [OTHER_1, OTHER_2, OTHER_1], k=3)  # all zero
    summary = summarize([first, second])
    assert summary.questions == 2
    assert summary.recall == 0.5
    assert summary.mrr == 0.5
    assert summary.hit_rate == 0.5
    assert summary.precision == 0.5
