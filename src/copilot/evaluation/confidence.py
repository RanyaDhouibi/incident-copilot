"""How much a score computed on a few questions can move: intervals by bootstrap."""

import random
from collections.abc import Sequence
from dataclasses import dataclass

from copilot.evaluation.metrics import QuestionScore, summarize

RESAMPLES = 2000
SEED = 0
TAIL = 0.025  # a 95% interval cuts 2.5% at each end


@dataclass(frozen=True)
class Interval:
    low: float
    high: float

    def __str__(self) -> str:
        return f"[{self.low:.2f}, {self.high:.2f}]"


@dataclass(frozen=True)
class SummaryIntervals:
    recall: Interval
    precision: Interval
    mrr: Interval
    hit_rate: Interval


def interval_of(values: list[float]) -> Interval:
    ordered = sorted(values)
    count = len(ordered)
    return Interval(ordered[int(count * TAIL)], ordered[min(count - 1, int(count * (1 - TAIL)))])


def bootstrap_intervals(
    scores: Sequence[QuestionScore], resamples: int = RESAMPLES, seed: int = SEED
) -> SummaryIntervals:
    """95% intervals of the four averages, by resampling the questions with replacement."""
    if not scores:
        raise ValueError("there is nothing to resample")
    rng = random.Random(seed)
    count = len(scores)
    summaries = [
        summarize([scores[rng.randrange(count)] for _ in range(count)]) for _ in range(resamples)
    ]
    return SummaryIntervals(
        recall=interval_of([item.recall for item in summaries]),
        precision=interval_of([item.precision for item in summaries]),
        mrr=interval_of([item.mrr for item in summaries]),
        hit_rate=interval_of([item.hit_rate for item in summaries]),
    )


def best_precision(expected_counts: Sequence[int], k: int) -> float:
    """The highest precision at k: only expected chunks are returned, and a question with
    fewer than k expected chunks cannot fill the k places."""
    if not expected_counts:
        raise ValueError("there is nothing to average")
    if k < 1:
        raise ValueError("k must be at least 1")
    return sum(min(count, k) / k for count in expected_counts) / len(expected_counts)
