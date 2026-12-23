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
from copilot.evaluation.index_recall import format_recall_report, measure_index_recall
from copilot.evaluation.injection import evaluate_attacks, scan_corpus
from copilot.evaluation.injection import format_report as format_injection_report
from copilot.evaluation.report import format_comparison, format_report, report_to_dict
from copilot.evaluation.runner import run_evaluation
from copilot.providers.embeddings import EmbeddingProvider
from copilot.providers.factory import get_embedding_provider, get_llm, get_reranker
from copilot.providers.llm import MockLLM
from copilot.repositories.api_keys import ApiKeyRepository
from copilot.services.answering import ABSTENTION_THRESHOLD, Answer, AnswerService
from copilot.services.api_keys import ROLES, generate_key, hash_key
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
from copilot.services.retention import DEFAULT_RETENTION_DAYS, apply_retention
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
    for item in answer.excluded:
        reasons = ", ".join(item.reasons)
        print(f"! Passage left out ({reasons}): {item.source_path}")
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
    elif llm_name == "extractive":
        print("\n(Extractive answer: sentences copied from the sources, nothing is generated.)")
    check = answer.check
    if check is not None and not answer.abstained:
        if answer.verified:
            print("Citations: all valid.")
        elif check.mixed_abstention:
            print("Citations: PROBLEM - the answer mixes NO_ANSWER with other text.")
        elif check.foreign_links:
            links = list(check.foreign_links)
            print(f"Citations: PROBLEM - links that are in no source: {links}.")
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


def create_key(session: Session, args: argparse.Namespace) -> None:
    name = args.name.strip()
    if not name or len(name) > 100:
        raise ValueError("The name must have 1 to 100 characters")
    key = generate_key()
    key_id = ApiKeyRepository(session).add(name, args.role, hash_key(key)).id
    session.commit()
    print(f"Key #{key_id} created for {name} (role: {args.role}).")
    print("Copy it now: it is shown only once and cannot be recovered.")
    print(key)


def revoke_key(session: Session, args: argparse.Namespace) -> None:
    result = ApiKeyRepository(session).revoke(args.key_id)
    if result == "not_found":
        raise ValueError(f"No key has the number {args.key_id}")
    session.commit()
    if result == "revoked":
        print(f"Key #{args.key_id} revoked.")
    else:
        print(f"Key #{args.key_id} was already revoked.")


def list_keys(session: Session) -> None:
    keys = ApiKeyRepository(session).list_all()
    if not keys:
        print("No API key yet.")
        return
    for key in keys:
        created = f"{key.created_at:%Y-%m-%d}"
        state = f"revoked {key.revoked_at:%Y-%m-%d}" if key.revoked_at else "active"
        print(f"#{key.id}  {key.name}  {key.role}  created {created}  {state}")


DEFAULT_ATTACKS = Path("data/eval/injection_attacks.json")


def injection_eval(args: argparse.Namespace) -> None:
    results = evaluate_attacks(args.attacks)
    scanned, flags = scan_corpus(args.corpus)
    print(format_injection_report(results, scanned, flags))


def purge_logs(session: Session, args: argparse.Namespace) -> None:
    report = apply_retention(session, args.days, dry_run=args.dry_run)
    session.commit()
    verb = "would delete" if args.dry_run else "deleted"
    print(f"Log older than {args.days} days (before {report.cutoff:%Y-%m-%d %H:%M} UTC):")
    print(
        f"  {verb}: questions {report.queries}, answers {report.answers}, "
        f"feedback {report.feedback}"
    )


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

    create_key_parser = commands.add_parser("create-key", help="Create an API key (shown once)")
    create_key_parser.add_argument("--name", required=True, help="Who or what will use the key")
    create_key_parser.add_argument("--role", choices=ROLES, default="reader")

    revoke_key_parser = commands.add_parser("revoke-key", help="Revoke an API key")
    revoke_key_parser.add_argument("key_id", type=int)

    commands.add_parser("list-keys", help="List the API keys, never their value")

    purge_parser = commands.add_parser(
        "purge-logs", help="Delete the log of questions and answers older than N days"
    )
    purge_parser.add_argument("--days", type=int, default=DEFAULT_RETENTION_DAYS)
    purge_parser.add_argument(
        "--dry-run", action="store_true", help="Only count what would be deleted"
    )

    injection_parser = commands.add_parser(
        "injection-eval", help="Measure the scan of passages on the poisoned passages"
    )
    injection_parser.add_argument("--attacks", type=Path, default=DEFAULT_ATTACKS)
    injection_parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)

    recall_parser = commands.add_parser(
        "index-recall", help="Measure what the vector index loses against an exact read"
    )
    recall_parser.add_argument("--questions", type=Path, default=Path("data/eval/questions.yaml"))
    return parser


def index_recall(session: Session, provider: EmbeddingProvider, args: argparse.Namespace) -> None:
    """Compare the index search with an exact read, on every evaluation question."""
    questions = load_questions(args.questions)
    print(format_recall_report(measure_index_recall(session, provider, questions)))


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
            elif args.command == "create-key":
                create_key(session, args)
            elif args.command == "revoke-key":
                revoke_key(session, args)
            elif args.command == "list-keys":
                list_keys(session)
            elif args.command == "purge-logs":
                purge_logs(session, args)
            elif args.command == "injection-eval":
                injection_eval(args)
            elif args.command == "index-recall":
                index_recall(session, get_embedding_provider(), args)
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
