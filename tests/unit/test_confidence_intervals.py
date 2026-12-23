import pytest

from copilot.evaluation.confidence import Interval, best_precision, bootstrap_intervals
from copilot.evaluation.metrics import QuestionScore, summarize


def score(recall: float, first_rank: int | None = 1) -> QuestionScore:
    return QuestionScore(
        recall=recall,
        precision=recall / 5,
        reciprocal_rank=1 / first_rank if first_rank else 0.0,
        first_rank=first_rank,
    )


def mixed(count: int) -> list[QuestionScore]:
    """Half of the questions are perfect, the other half are missed."""
    return [score(1.0) if index % 2 == 0 else score(0.0, None) for index in range(count)]


def test_identical_scores_give_a_single_point() -> None:
    intervals = bootstrap_intervals([score(1.0)] * 10)
    assert intervals.recall.low == intervals.recall.high == 1.0
    assert intervals.hit_rate.low == intervals.hit_rate.high == 1.0


def test_the_interval_contains_the_average() -> None:
    scores = mixed(40)
    intervals = bootstrap_intervals(scores)
    mean = summarize(scores)
    assert intervals.recall.low <= mean.recall <= intervals.recall.high
    assert intervals.mrr.low <= mean.mrr <= intervals.mrr.high
    assert intervals.hit_rate.low <= mean.hit_rate <= intervals.hit_rate.high


def test_the_same_seed_gives_the_same_interval() -> None:
    scores = mixed(30)
    assert bootstrap_intervals(scores, seed=1) == bootstrap_intervals(scores, seed=1)


def test_more_questions_give_a_narrower_interval() -> None:
    few = bootstrap_intervals(mixed(20)).recall
    many = bootstrap_intervals(mixed(200)).recall
    assert many.high - many.low < few.high - few.low


def test_there_must_be_something_to_resample() -> None:
    with pytest.raises(ValueError):
        bootstrap_intervals([])


def test_an_interval_is_written_with_two_decimals() -> None:
    assert str(Interval(0.8, 0.953)) == "[0.80, 0.95]"


def test_the_best_precision_is_capped_by_the_expected_chunks() -> None:
    assert best_precision([1, 1, 2, 6], 5) == pytest.approx((0.2 + 0.2 + 0.4 + 1.0) / 4)


def test_the_best_precision_needs_questions_and_a_positive_k() -> None:
    with pytest.raises(ValueError):
        best_precision([], 5)
    with pytest.raises(ValueError):
        best_precision([1], 0)
