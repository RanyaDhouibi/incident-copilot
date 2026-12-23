from collections import defaultdict
from dataclasses import asdict
from statistics import median
from typing import Any

from copilot.evaluation.confidence import RESAMPLES, SEED, best_precision, bootstrap_intervals
from copilot.evaluation.dataset import CATEGORIES
from copilot.evaluation.metrics import QuestionScore, Summary, summarize
from copilot.evaluation.runner import EvalReport, QuestionResult

SHOWN_RESULTS = 3


def answerable_results(report: EvalReport) -> list[QuestionResult]:
    return [result for result in report.results if result.score is not None]


def no_answer_results(report: EvalReport) -> list[QuestionResult]:
    return [result for result in report.results if result.score is None]


def summary_by_category(report: EvalReport) -> dict[str, Summary]:
    groups: dict[str, list[QuestionScore]] = defaultdict(list)
    for result in answerable_results(report):
        if result.score is not None:
            groups[result.question.category].append(result.score)
    return {category: summarize(groups[category]) for category in CATEGORIES if category in groups}


def overall_summary(report: EvalReport) -> Summary:
    scores = [result.score for result in report.results if result.score is not None]
    return summarize(scores)


def short(source: str, heading: str) -> str:
    return f"{source} > " + " > ".join(heading.split(" > ")[-2:])


def row(name: str, summary: Summary) -> str:
    return (
        f"{name:<18}{summary.questions:>3}  {summary.recall:>6.2f}  "
        f"{summary.precision:>9.2f}  {summary.mrr:>5.2f}  {summary.hit_rate:>5.2f}"
    )


def interval_lines(report: EvalReport) -> list[str]:
    """The 95% intervals of ALL and the best precision that these questions allow."""
    answerable = answerable_results(report)
    scores = [result.score for result in answerable if result.score is not None]
    intervals = bootstrap_intervals(scores)
    ceiling = best_precision([len(result.question.expected) for result in answerable], report.k)
    return [
        "",
        f"95% intervals on ALL ({RESAMPLES} resamples of the questions, seed {SEED}):",
        f"  recall {intervals.recall}  precision {intervals.precision}  "
        f"mrr {intervals.mrr}  hit {intervals.hit_rate}",
        f"Best possible precision at k={report.k}: {ceiling:.2f} "
        "(every expected chunk found, nothing else returned)",
    ]


def format_report(report: EvalReport) -> str:
    overall = overall_summary(report)
    lines = [
        f"Evaluation on {overall.questions} answerable questions, k={report.k}",
        "",
        f"{'category':<18}{'n':>3}  {'recall':>6}  {'precision':>9}  {'mrr':>5}  {'hit':>5}",
    ]
    lines += [row(category, summary) for category, summary in summary_by_category(report).items()]
    lines.append(row("ALL", overall))
    lines += interval_lines(report)

    misses = [
        result
        for result in answerable_results(report)
        if result.score is not None and result.score.recall < 1
    ]
    lines += ["", f"Questions without a complete answer ({len(misses)}):"]
    for result in misses:
        score = result.score
        if score is None:
            continue
        rank = score.first_rank if score.first_rank else "none"
        lines.append(
            f"  {result.question.id} [{result.question.category}] "
            f"recall {score.recall:.2f}, first relevant rank: {rank}"
        )
        lines.append(f"     Q: {result.question.question}")
        for item in result.question.expected:
            lines.append(f"     expected: {short(item.source, item.section)}")
        for position, (source, heading) in enumerate(result.ranked[:SHOWN_RESULTS], start=1):
            lines.append(f"     {position}. {short(source, heading)}")

    answerable_tops = [
        result.top_score for result in answerable_results(report) if result.top_score is not None
    ]
    lines += ["", "Questions without any answer in the corpus (best score returned):"]
    for result in no_answer_results(report):
        top = f"{result.top_score:.3f}" if result.top_score is not None else "none"
        lines.append(f"  {result.question.id} {top}  {result.question.question}")
    if answerable_tops:
        lines.append(
            f"Best score of the answerable questions: min {min(answerable_tops):.3f}, "
            f"median {median(answerable_tops):.3f}"
        )
    return "\n".join(lines)


def report_to_dict(report: EvalReport) -> dict[str, Any]:
    """A JSON-friendly version of the report, to compare two runs."""
    questions = []
    for result in report.results:
        score = result.score
        questions.append(
            {
                "id": result.question.id,
                "category": result.question.category,
                "question": result.question.question,
                "top_score": result.top_score,
                "first_rank": score.first_rank if score else None,
                "recall": score.recall if score else None,
                "precision": score.precision if score else None,
                "reciprocal_rank": score.reciprocal_rank if score else None,
                "returned": [list(item) for item in result.ranked],
            }
        )
    return {
        "k": report.k,
        "overall": asdict(overall_summary(report)),
        "by_category": {
            category: asdict(summary) for category, summary in summary_by_category(report).items()
        },
        "questions": questions,
    }


BASELINE_VARIANT = "heading_and_content"


def recall_by_question(report: EvalReport) -> dict[str, float]:
    return {
        result.question.id: result.score.recall
        for result in answerable_results(report)
        if result.score is not None
    }


def format_comparison(reports: dict[str, EvalReport]) -> str:
    """Side-by-side scores of several variants, and the questions that changed."""
    names = list(reports)
    lines = [f"{'variant':<26}{'recall':>6}  {'precision':>9}  {'mrr':>5}  {'hit':>5}"]
    for name, report in reports.items():
        summary = overall_summary(report)
        lines.append(
            f"{name:<26}{summary.recall:>6.2f}  {summary.precision:>9.2f}  "
            f"{summary.mrr:>5.2f}  {summary.hit_rate:>5.2f}"
        )

    per_category = {name: summary_by_category(report) for name, report in reports.items()}
    lines += ["", "Recall by category"]
    lines.append(f"{'category':<18}" + "".join(f"{name.split('_')[0]:>10}" for name in names))
    for category in CATEGORIES:
        if category in per_category[names[0]]:
            values = "".join(f"{per_category[name][category].recall:>10.2f}" for name in names)
            lines.append(f"{category:<18}{values}")

    if BASELINE_VARIANT in reports:
        base = recall_by_question(reports[BASELINE_VARIANT])
        for name in names:
            if name == BASELINE_VARIANT:
                continue
            current = recall_by_question(reports[name])
            better = [question for question in base if current[question] > base[question]]
            worse = [question for question in base if current[question] < base[question]]
            lines += [
                "",
                f"{name} compared with {BASELINE_VARIANT}:",
                f"  better: {', '.join(better) or 'none'}",
                f"  worse:  {', '.join(worse) or 'none'}",
            ]
    return "\n".join(lines)
