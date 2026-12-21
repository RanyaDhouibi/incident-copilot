import json

from copilot.evaluation.dataset import EvalQuestion, Expected
from copilot.evaluation.report import (
    format_report,
    overall_summary,
    report_to_dict,
    summary_by_category,
)
from copilot.evaluation.runner import run_evaluation
from copilot.services.search import SearchHit

GOOD = Expected(source="a.md", section="S1")
OTHER = Expected(source="b.md", section="S2")


def hit(source: str, heading: str, score: float) -> SearchHit:
    return SearchHit(
        chunk_id=1, source_path=source, heading_path=heading, content="", score=score, meta={}
    )


QUESTIONS = [
    EvalQuestion(id="q1", category="symptom", question="found", expected=(GOOD,)),
    EvalQuestion(id="q2", category="symptom", question="missed", expected=(OTHER,)),
    EvalQuestion(id="q3", category="no_answer", question="nothing here"),
]
ANSWERS = {
    "found": [hit("a.md", "Doc > S1", 0.9), hit("c.md", "Doc > S3", 0.5)],
    "missed": [hit("c.md", "Doc > S3", 0.8)],
    "nothing here": [hit("c.md", "Doc > S3", 0.6)],
}


def search(text: str, limit: int) -> list[SearchHit]:
    return ANSWERS[text][:limit]


def test_answerable_questions_are_scored_per_category() -> None:
    report = run_evaluation(search, QUESTIONS, k=2)
    summary = summary_by_category(report)["symptom"]
    assert summary.questions == 2
    assert summary.recall == 0.5
    assert summary.hit_rate == 0.5
    assert overall_summary(report).questions == 2


def test_a_no_answer_question_is_not_scored_but_keeps_its_best_score() -> None:
    report = run_evaluation(search, QUESTIONS, k=2)
    no_answer = report.results[2]
    assert no_answer.score is None
    assert no_answer.top_score == 0.6


def test_the_report_lists_the_questions_that_missed() -> None:
    text = format_report(run_evaluation(search, QUESTIONS, k=2))
    assert "q2 [symptom]" in text
    assert "expected: b.md > S2" in text
    assert "q1 [symptom]" not in text
    assert "q3 0.600" in text


def test_the_report_can_be_saved_as_json() -> None:
    data = report_to_dict(run_evaluation(search, QUESTIONS, k=2))
    restored = json.loads(json.dumps(data))
    assert restored["overall"]["questions"] == 2
    assert restored["questions"][2]["recall"] is None
