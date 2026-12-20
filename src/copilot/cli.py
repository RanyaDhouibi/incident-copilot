import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from copilot.core.config import get_settings
from copilot.core.logging import setup_logging
from copilot.db.session import dispose_engine, get_engine
from copilot.providers.embeddings import EmbeddingProvider
from copilot.providers.factory import get_embedding_provider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import (
    NEW,
    RESTORED,
    UNCHANGED,
    UPDATED,
    IngestionReport,
    IngestionService,
)

logger = logging.getLogger(__name__)
DEFAULT_CORPUS = Path("data/corpus")


def ingest(session: Session, corpus_dir: Path) -> IngestionReport:
    """Store the corpus in one transaction: everything is kept, or nothing is."""
    try:
        report = IngestionService(session).ingest_corpus(corpus_dir)
    except Exception:
        session.rollback()
        raise
    session.commit()
    return report


def index_chunks(session: Session, provider: EmbeddingProvider) -> int:
    """Embed the chunks that have no embedding yet, in one transaction."""
    try:
        count = IndexingService(session, provider).index_missing()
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="copilot")
    commands = parser.add_subparsers(dest="command", required=True)

    ingest_parser = commands.add_parser("ingest", help="Store the corpus in the database")
    ingest_parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)

    commands.add_parser("index", help="Compute the embeddings of the chunks that have none")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(get_settings().log_level)
    try:
        with Session(get_engine()) as session:
            if args.command == "ingest":
                print_report(ingest(session, args.corpus))
            else:
                count = index_chunks(session, get_embedding_provider())
                print(f"{count} chunks embedded")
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
