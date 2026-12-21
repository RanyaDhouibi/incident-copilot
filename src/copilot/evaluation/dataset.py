from dataclasses import dataclass
from pathlib import Path

import yaml

CATEGORIES = (
    "symptom",
    "error_code",
    "alert",
    "service_confusion",
    "stale_doc",
    "similar_incident",
    "no_answer",
)
NO_ANSWER = "no_answer"


@dataclass(frozen=True)
class Expected:
    """A chunk that should be found, designated in a way that survives re-ingestion."""

    source: str
    section: str

    def matches(self, source_path: str, heading_path: str) -> bool:
        same_section = heading_path == self.section or heading_path.endswith(" > " + self.section)
        return source_path == self.source and same_section


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    category: str
    question: str
    expected: tuple[Expected, ...] = ()
    service: str | None = None
    note: str = ""

    @property
    def answerable(self) -> bool:
        return bool(self.expected)


def parse_question(raw: dict, seen_ids: set[str]) -> EvalQuestion:
    question_id = str(raw.get("id", "")).strip()
    if not question_id:
        raise ValueError("a question has no id")
    if question_id in seen_ids:
        raise ValueError(f"{question_id}: duplicate id")
    category = raw.get("category")
    if category not in CATEGORIES:
        raise ValueError(f"{question_id}: unknown category {category!r}")
    text = str(raw.get("question", "")).strip()
    if not text:
        raise ValueError(f"{question_id}: empty question")
    expected = tuple(
        Expected(source=item["source"], section=item["section"])
        for item in raw.get("expected") or []
    )
    if category == NO_ANSWER and expected:
        raise ValueError(f"{question_id}: a no_answer question must not expect a chunk")
    if category != NO_ANSWER and not expected:
        raise ValueError(f"{question_id}: an answerable question needs at least one expected chunk")
    return EvalQuestion(
        id=question_id,
        category=category,
        question=text,
        expected=expected,
        service=raw.get("service"),
        note=str(raw.get("note", "")),
    )


def load_questions(path: Path) -> list[EvalQuestion]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data.get("questions"):
        raise ValueError("the file must contain a non-empty 'questions' list")
    seen_ids: set[str] = set()
    questions = []
    for raw in data["questions"]:
        question = parse_question(raw, seen_ids)
        seen_ids.add(question.id)
        questions.append(question)
    return questions
