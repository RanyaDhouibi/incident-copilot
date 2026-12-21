from collections.abc import Sequence
from dataclasses import dataclass

from copilot.evaluation.dataset import Expected

Ranked = tuple[str, str]  # (source_path, heading_path) of a returned chunk, best first


@dataclass(frozen=True)
class QuestionScore:
    recall: float
    precision: float
    reciprocal_rank: float
    first_rank: int | None  # 1-based rank of the first relevant chunk, None if absent


@dataclass(frozen=True)
class Summary:
    questions: int
    recall: float
    precision: float
    mrr: float
    hit_rate: float


def score_question(expected: Sequence[Expected], ranked: Sequence[Ranked], k: int) -> QuestionScore:
    """Score the k best chunks returned for one answerable question."""
    if k < 1:
        raise ValueError("k must be at least 1")
    if not expected:
        raise ValueError("an answerable question needs at least one expected chunk")
    top = ranked[:k]

    found = {item for item in expected for source, heading in top if item.matches(source, heading)}
    relevant_ranks = [
        rank
        for rank, (source, heading) in enumerate(top, start=1)
        if any(item.matches(source, heading) for item in expected)
    ]
    first_rank = relevant_ranks[0] if relevant_ranks else None
    return QuestionScore(
        recall=len(found) / len(expected),
        precision=len(relevant_ranks) / len(top) if top else 0.0,
        reciprocal_rank=1 / first_rank if first_rank else 0.0,
        first_rank=first_rank,
    )


def summarize(scores: Sequence[QuestionScore]) -> Summary:
    """Average the scores of several questions."""
    if not scores:
        raise ValueError("there is nothing to summarize")
    count = len(scores)
    return Summary(
        questions=count,
        recall=sum(score.recall for score in scores) / count,
        precision=sum(score.precision for score in scores) / count,
        mrr=sum(score.reciprocal_rank for score in scores) / count,
        hit_rate=sum(score.first_rank is not None for score in scores) / count,
    )
