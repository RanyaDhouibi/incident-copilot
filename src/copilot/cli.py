import argparse
import json
import logging
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from copilot.core.config import get_settings
from copilot.core.logging import setup_logging
from copilot.db.session import dispose_engine, get_engine
from copilot.evaluation.dataset import load_questions
from copilot.evaluation.experiment import compare_variants
from copilot.evaluation.report import format_comparison, format_report, report_to_dict
from copilot.evaluation.runner import run_evaluation
from copilot.providers.embeddings import EmbeddingProvider
from copilot.providers.factory import get_embedding_provider, get_llm, get_reranker
from copilot.providers.llm import MockLLM
from copilot.services.answering import ABSTENTION_THRESHOLD, Answer, AnswerService
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import (
    NEW,
    RESTORED,
    UNCHANGED,
    UPDATED,
    IngestionReport,
    IngestionService,
)
from copilot.services.prompting import build_messages
from copilot.services.search import DEFAULT_MODE, SEARCH_MODES, SearchService

logger = logging.getLogger(__name__)
DEFAULT_CORPUS = Path("data/corpus")
DEFAULT_QUESTIONS = Path("data/eval/questions.yaml")
PREVIEW_LENGTH = 150


def ingest(session: Session, corpus_dir: Path) -> IngestionReport:
    """Store the corpus in one transaction: everything is kept, or nothing is."""
    try:
        report = IngestionService(session).ingest_corpus(corpus_dir)
    except Exception:
        session.rollback()
        raise
    session.commit()
    return report


def index_chunks(session: Session, provider: EmbeddingProvider, rebuild: bool = False) -> int:
    """Embed the chunks without embedding (all of them if rebuild), in one transaction."""
    try:
        service = IndexingService(session, provider)
        count = service.rebuild() if rebuild else service.index_missing()
    except Exception:
        session.rollback()
        raise
    session.commit()
    return count


def print_report(report: IngestionReport) -> None:
    for source_path, outcome in report.outcomes.items():
        print(f"{outcome:10s} {source_path}")
    statuses = (NEW, UPDATED, RESTORED, UNCHANGED)
    summary = ", ".join(f"{report.count(status)} {status}" for status in statuses)
    print(f"\n{len(report.outcomes)} documents: {summary}")


def print_hits(session: Session, provider: EmbeddingProvider, args: argparse.Namespace) -> None:
    service = SearchService(session, provider, get_reranker())
    hits = service.search(
        args.query,
        args.limit,
        args.service,
        mode=args.mode,
        doc_type=args.doc_type,
        max_per_document=args.max_per_document,
        rerank=args.rerank,
        blend=args.blend,
    )
    if not hits:
        print("No result. Did you run `index` after `ingest`?")
    for hit in hits:
        preview = " ".join(hit.content.split())[:PREVIEW_LENGTH]
        print(f"{hit.score:.3f}  {hit.heading_path}")
        print(f"       {hit.source_path}")
        if hit.warning:
            print(f"       ! {hit.warning}")
        print(f"       {preview}\n")


def print_answer(answer: Answer, threshold: float, llm_name: str) -> None:
    """Show the evidence, the sources, the answer and what the citation check found."""
    print(f"Evidence: best reranker score {answer.best_score:.2f} (threshold {threshold:.2f})")
    print("\nSources:")
    for number, hit in enumerate(answer.sources, start=1):
        print(f"  [{number}] {hit.heading_path}")
        print(f"      {hit.source_path}")
        if hit.warning:
            print(f"      ! {hit.warning}")
    if answer.abstained:
        if answer.reason == "weak_evidence":
            print("\nNo answer (weak evidence, the model was not called):")
        else:
            print("\nNo answer (the model found nothing in the sources):")
    else:
        print("\nAnswer:")
    print(answer.text)
    if llm_name == "mock":
        print("\n(Mock model: this text is scripted, it is not a real answer.)")
    check = answer.check
    if check is not None and not answer.abstained:
        if answer.verified:
            print("Citations: all valid.")
        elif check.mixed_abstention:
            print("Citations: PROBLEM - the answer mixes NO_ANSWER with other text.")
        elif not check.cited:
            print("Citations: PROBLEM - the answer cites no source.")
        else:
            print(
                f"Citations: PROBLEM - invalid numbers {list(check.invalid)}, "
                f"uncited statements {len(check.uncited)}."
            )
    print(f"Tokens: prompt {answer.prompt_tokens}, completion {answer.completion_tokens}")


def answer_question(
    session: Session, provider: EmbeddingProvider, args: argparse.Namespace
) -> None:
    """Answer one question from the documentation, or say that the evidence is too weak."""
    search = SearchService(session, provider, get_reranker())
    llm = MockLLM([args.mock_reply]) if args.mock_reply else get_llm()
    service = AnswerService(search, llm, args.threshold)
    answer = service.answer(args.query, args.limit, args.service, args.doc_type)
    if args.show_prompt:
        for message in build_messages(args.query, answer.sources):
            print(f"--- {message.role}\n{message.content}\n")
    print_answer(answer, args.threshold, llm.name)


def evaluate(session: Session, provider: EmbeddingProvider, args: argparse.Namespace) -> None:
    """Ask every evaluation question to the search and print the scores."""
    service = SearchService(session, provider, get_reranker())
    questions = load_questions(args.questions)
    report = run_evaluation(
        lambda text, limit: service.search(
            text,
            limit,
            mode=args.mode,
            max_per_document=args.max_per_document,
            rerank=args.rerank,
            blend=args.blend,
        ),
        questions,
        args.k,
    )
    if not any(result.ranked for result in report.results):
        print("No result at all. Did you run `ingest` and `index`?")
        return
    print(format_report(report))
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(report_to_dict(report), indent=2, ensure_ascii=False)
        args.output.write_text(content + "\n", encoding="utf-8")
        print(f"\nDetails saved in {args.output}")


def run_experiment(session: Session, provider: EmbeddingProvider, args: argparse.Namespace) -> None:
    """Compare the ways of building the embedded text. Nothing is saved in the database."""
    questions = load_questions(args.questions)
    reports = compare_variants(session, provider, questions, args.k)
    print(format_comparison(reports))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="copilot")
    commands = parser.add_subparsers(dest="command", required=True)

    ingest_parser = commands.add_parser("ingest", help="Store the corpus in the database")
    ingest_parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)

    index_parser = commands.add_parser(
        "index", help="Compute the embeddings of the chunks that have none"
    )
    index_parser.add_argument(
        "--rebuild", action="store_true", help="Compute all the embeddings again"
    )

    search_parser = commands.add_parser("search", help="Find the chunks closest to a question")
    search_parser.add_argument("query")
    search_parser.add_argument("--limit", type=int, default=5)
    search_parser.add_argument("--service")
    search_parser.add_argument("--doc-type")
    search_parser.add_argument("--mode", choices=SEARCH_MODES, default=DEFAULT_MODE)
    search_parser.add_argument("--max-per-document", type=int, default=None)
    search_parser.add_argument("--rerank", action="store_true")
    search_parser.add_argument("--blend", action="store_true")

    answer_parser = commands.add_parser("answer", help="Answer a question from the documentation")
    answer_parser.add_argument("query")
    answer_parser.add_argument("--limit", type=int, default=5)
    answer_parser.add_argument("--service")
    answer_parser.add_argument("--doc-type")
    answer_parser.add_argument("--threshold", type=float, default=ABSTENTION_THRESHOLD)
    answer_parser.add_argument("--mock-reply", help="Script the reply of the mock model")
    answer_parser.add_argument("--show-prompt", action="store_true")

    eval_parser = commands.add_parser("eval", help="Score the search on the evaluation questions")
    eval_parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    eval_parser.add_argument("--k", type=int, default=5)
    eval_parser.add_argument("--mode", choices=SEARCH_MODES, default=DEFAULT_MODE)
    eval_parser.add_argument("--max-per-document", type=int, default=None)
    eval_parser.add_argument("--rerank", action="store_true")
    eval_parser.add_argument("--blend", action="store_true")
    eval_parser.add_argument("--output", type=Path)

    experiment_parser = commands.add_parser(
        "experiment", help="Compare ways to build the text that is embedded"
    )
    experiment_parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    experiment_parser.add_argument("--k", type=int, default=5)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(get_settings().log_level)
    try:
        with Session(get_engine()) as session:
            if args.command == "ingest":
                print_report(ingest(session, args.corpus))
            elif args.command == "index":
                count = index_chunks(session, get_embedding_provider(), args.rebuild)
                print(f"{count} chunks embedded")
            elif args.command == "search":
                print_hits(session, get_embedding_provider(), args)
            elif args.command == "answer":
                answer_question(session, get_embedding_provider(), args)
            elif args.command == "eval":
                evaluate(session, get_embedding_provider(), args)
            else:
                run_experiment(session, get_embedding_provider(), args)
    except (ValueError, OSError) as exc:
        logger.error("Command failed, no change was saved: %s", exc)
        return 1
    except SQLAlchemyError as exc:
        logger.error("Database error, no change was saved: %s", exc)
        return 1
    finally:
        dispose_engine()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
