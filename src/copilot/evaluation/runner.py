from collections.abc import Callable, Sequence
from dataclasses import dataclass

from copilot.evaluation.dataset import EvalQuestion
from copilot.evaluation.metrics import QuestionScore, Ranked, score_question
from copilot.services.search import SearchHit

SearchFunction = Callable[[str, int], Sequence[SearchHit]]


@dataclass(frozen=True)
class QuestionResult:
    question: EvalQuestion
    ranked: tuple[Ranked, ...]
    top_score: float | None
    score: QuestionScore | None  # None for questions without an expected answer


@dataclass(frozen=True)
class EvalReport:
    k: int
    results: tuple[QuestionResult, ...]


def run_evaluation(search: SearchFunction, questions: Sequence[EvalQuestion], k: int) -> EvalReport:
    """Ask every question to the search function and score the k best chunks."""
    results = []
    for question in questions:
        hits = search(question.question, k)
        ranked = tuple((hit.source_path, hit.heading_path) for hit in hits)
        score = score_question(question.expected, ranked, k) if question.answerable else None
        top_score = hits[0].score if hits else None
        results.append(QuestionResult(question, ranked, top_score, score))
    return EvalReport(k=k, results=tuple(results))
