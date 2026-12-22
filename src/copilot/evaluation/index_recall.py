"""Measures what the HNSW index loses compared with an exact read of the same database."""

from dataclasses import dataclass

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, DocumentVersion
from copilot.evaluation.dataset import EvalQuestion, Expected
from copilot.providers.embeddings import EmbeddingProvider
from copilot.repositories.chunks import ChunkRepository, SimilarChunk
from copilot.services.search import CANDIDATES

# The rule written before the measurement, in data/eval/README.md (section E9b).
MIN_MEAN_OVERLAP = 0.99
MAX_LOST = 0
MAX_INCOMPLETE = 1
# Above the number of chunks: an index search with this limit should return all of them.
EVERYTHING = 200
PERFECT = 1.0 - 1e-9


@dataclass(frozen=True)
class QuestionRecall:
    question_id: str
    category: str
    overlap: float
    returned: int
    lost: bool


@dataclass(frozen=True)
class RecallReport:
    total_chunks: int
    k: int
    results: tuple[QuestionRecall, ...]

    @property
    def mean_overlap(self) -> float:
        return sum(item.overlap for item in self.results) / len(self.results)

    @property
    def min_overlap(self) -> float:
        return min(item.overlap for item in self.results)

    @property
    def incomplete_count(self) -> int:
        return sum(1 for item in self.results if item.returned != self.total_chunks)

    @property
    def lost_count(self) -> int:
        return sum(1 for item in self.results if item.lost)


def share_found(exact: list[int], found: list[int]) -> float:
    """The share of the exact chunks that the index search also returned."""
    if not exact:
        return 1.0
    return len(set(exact) & set(found)) / len(set(exact))


def is_expected_lost(
    expected: tuple[Expected, ...], exact: list[SimilarChunk], found: list[SimilarChunk]
) -> bool:
    """True when an expected chunk is in the exact top but not in the index top."""

    def present(items: list[SimilarChunk], wanted: Expected) -> bool:
        return any(wanted.matches(item.source_path, item.chunk.heading_path) for item in items)

    return any(present(exact, wanted) and not present(found, wanted) for wanted in expected)


def count_current_chunks(session: Session) -> int:
    statement = (
        select(func.count(Chunk.id))
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .where(DocumentVersion.is_current.is_(True), Chunk.embedding.is_not(None))
    )
    return session.scalar(statement) or 0


def measure_index_recall(
    session: Session,
    provider: EmbeddingProvider,
    questions: list[EvalQuestion],
    k: int = CANDIDATES,
) -> RecallReport:
    if not questions:
        raise ValueError("there is no question to measure")
    repository = ChunkRepository(session)
    total = count_current_chunks(session)
    everything = max(EVERYTHING, total + 1)
    results = []
    for question in questions:
        vector = provider.embed_query(question.question)
        found = repository.search_similar(vector, limit=k)
        returned = len(repository.search_similar(vector, limit=everything))
        session.execute(text("SET LOCAL enable_indexscan = off"))
        exact = repository.search_similar(vector, limit=k)
        exact_count = len(repository.search_similar(vector, limit=everything))
        session.execute(text("SET LOCAL enable_indexscan = on"))
        if exact_count != total:
            raise ValueError(f"the exact read returned {exact_count} of {total} chunks")
        results.append(
            QuestionRecall(
                question_id=question.id,
                category=question.category,
                overlap=share_found(
                    [item.chunk.id for item in exact], [item.chunk.id for item in found]
                ),
                returned=returned,
                lost=is_expected_lost(question.expected, exact, found),
            )
        )
    return RecallReport(total_chunks=total, k=k, results=tuple(results))


def keep_index(report: RecallReport) -> bool:
    """The rule written before the measurement."""
    return (
        report.mean_overlap >= MIN_MEAN_OVERLAP
        and report.lost_count <= MAX_LOST
        and report.incomplete_count <= MAX_INCOMPLETE
    )


def format_recall_report(report: RecallReport) -> str:
    lines = [
        f"Current embedded chunks: {report.total_chunks}",
        f"Questions: {len(report.results)}, top {report.k} (CANDIDATES)",
        "",
    ]
    differing = [
        item
        for item in report.results
        if item.overlap < PERFECT or item.returned != report.total_chunks or item.lost
    ]
    if differing:
        lines.append("Questions where the index differs from the exact read:")
        lines.append("id    category              overlap  returned  expected lost")
        for item in differing:
            lost = "yes" if item.lost else "no"
            lines.append(
                f"{item.question_id:<5} {item.category:<20} {item.overlap:>8.2f} "
                f"{item.returned:>9}  {lost}"
            )
        lines.append("")
    measures = [
        ("A. Mean overlap", f"{report.mean_overlap:.4f}", "1.0000", report.mean_overlap >= PERFECT),
        (
            "A. Minimum overlap",
            f"{report.min_overlap:.4f}",
            "1.0000",
            report.min_overlap >= PERFECT,
        ),
        (
            "B. Questions missing some chunks",
            str(report.incomplete_count),
            "0",
            not report.incomplete_count,
        ),
        ("C. Expected chunks lost", str(report.lost_count), "0", not report.lost_count),
    ]
    for label, measured, predicted, _ in measures:
        lines.append(f"{label}: {measured} (predicted: {predicted})")
    right = sum(1 for *_, is_right in measures if is_right)
    lines.append(f"Predictions right: {right} of {len(measures)}")
    lines.append("")
    lines.append(
        f"Rule: mean overlap at least {MIN_MEAN_OVERLAP}, at most {MAX_LOST} lost, "
        f"at most {MAX_INCOMPLETE} question missing some chunks"
    )
    lines.append(f"Verdict: {'KEEP' if keep_index(report) else 'REJECT'}")
    return "\n".join(lines)
