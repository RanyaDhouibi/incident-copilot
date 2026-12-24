"""Ask every evaluation question to the whole pipeline and measure the answers (step E12).

python -m copilot.evaluation.answers_run --output data/eval/results/e12-run1.json
python -m copilot.evaluation.answers_run --compare run1.json run2.json
"""

import argparse
import json
import time
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from copilot.core.config import get_settings
from copilot.db.session import dispose_engine, get_engine
from copilot.evaluation.answers import (
    QuestionResult,
    changed_verdicts,
    evaluate_answer,
    failed_result,
    format_measures,
    measure,
)
from copilot.evaluation.dataset import load_questions
from copilot.providers.factory import get_embedding_provider, get_llm, get_reranker
from copilot.providers.llm import LLMError
from copilot.services.answering import ABSTENTION_THRESHOLD, AnswerService
from copilot.services.search import SearchService

DEFAULT_QUESTIONS = Path("data/eval/questions.yaml")
SOURCES_PER_ANSWER = 5


def progress_line(result: QuestionResult, seconds: float) -> str:
    if result.written:
        status = "written"
    elif result.reason == "error":
        status = "FAILED (model service)"
    else:
        status = f"abstained ({result.reason})"
    return (
        f"{result.question_id:>4} {result.category:<17} {status:<26} "
        f"valid={result.valid!s:<5} {seconds:.1f}s"
    )


def run(args: argparse.Namespace) -> int:
    questions = load_questions(args.questions)
    if args.first:
        questions = questions[: args.first]
    settings = get_settings()
    llm = get_llm()
    model = settings.llm_model if settings.llm_provider == "openai_compatible" else llm.name
    results: list[QuestionResult] = []
    started = time.perf_counter()
    try:
        with Session(get_engine()) as session:
            search = SearchService(session, get_embedding_provider(), get_reranker())
            service = AnswerService(search, llm, ABSTENTION_THRESHOLD)
            for question in questions:
                begun = time.perf_counter()
                try:
                    answer = service.answer(question.question, SOURCES_PER_ANSWER)
                    result = evaluate_answer(question, answer)
                except LLMError as error:
                    result = failed_result(question, str(error))
                results.append(result)
                print(progress_line(result, time.perf_counter() - begun), flush=True)
                if result.reason == "error":
                    print(f"       {result.text}", flush=True)
    except LLMError as error:
        print(f"Run aborted: {error}")
        return 1
    finally:
        dispose_engine()
    measures = measure(results)
    print()
    print(format_measures(measures))
    if args.output is not None:
        meta = {
            "model": model,
            "provider": settings.llm_provider,
            "date": date.today().isoformat(),
            "questions": len(results),
            "seconds": round(time.perf_counter() - started),
            "threshold": ABSTENTION_THRESHOLD,
            "sources_per_answer": SOURCES_PER_ANSWER,
            "max_tokens": settings.llm_max_tokens,
        }
        payload = {
            "meta": meta,
            "measures": asdict(measures),
            "results": [asdict(item) for item in results],
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        print(f"Written: {args.output}")
    return 0


def load_results(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["results"]


def compare(first: Path, second: Path) -> int:
    changed = changed_verdicts(load_results(first), load_results(second))
    print(f"Questions whose citation verdict changed between the two runs: {len(changed)}")
    if changed:
        print(", ".join(changed))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure the answers of the whole pipeline.")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--output", type=Path, help="Write the details of the run (JSON).")
    parser.add_argument("--first", type=int, help="Only the first N questions (to test the tool).")
    parser.add_argument(
        "--compare", nargs=2, type=Path, metavar=("RUN1", "RUN2"), help="M8 on two JSON runs."
    )
    args = parser.parse_args(argv)
    if args.compare:
        return compare(*args.compare)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
