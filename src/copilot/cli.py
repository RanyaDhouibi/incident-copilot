import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from copilot.core.config import get_settings
from copilot.core.logging import setup_logging
from copilot.db.session import dispose_engine, get_engine
from copilot.rag.ingestion.parsing import ParseError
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


def print_report(report: IngestionReport) -> None:
    for source_path, outcome in report.outcomes.items():
        print(f"{outcome:10s} {source_path}")
    statuses = (NEW, UPDATED, RESTORED, UNCHANGED)
    summary = ", ".join(f"{report.count(status)} {status}" for status in statuses)
    print(f"\n{len(report.outcomes)} documents: {summary}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="copilot")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest_parser = commands.add_parser("ingest", help="Store the corpus in the database")
    ingest_parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    args = parser.parse_args(argv)

    setup_logging(get_settings().log_level)
    try:
        with Session(get_engine()) as session:
            report = ingest(session, args.corpus)
    except (ParseError, OSError) as exc:
        logger.error("Ingestion failed, nothing was stored: %s", exc)
        return 1
    except SQLAlchemyError as exc:
        logger.error("Database error, nothing was stored: %s", exc)
        return 1
    finally:
        dispose_engine()
    print_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
