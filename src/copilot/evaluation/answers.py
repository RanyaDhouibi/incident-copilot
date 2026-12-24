"""What a real language model does with the retrieved sources (step E12).

The measures M1 to M8 and their predictions were written in data/eval/README.md before the
first run. M2, M3, M4, M6 and M7 are computed on the written answers (not abstained) to
answerable questions. M5 counts the written answers to unanswerable questions.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from copilot.evaluation.dataset import EvalQuestion
from copilot.services.answering import Answer
from copilot.services.prompting import format_source

# Typographic hyphens that a model may write instead of "-".
HYPHENS = "\u2010\u2011\u2012\u2013\u2212"
_STRAIGHTEN = {ord(char): "-" for char in HYPHENS}
# Text between backticks, or a code such as ORD-5101 (also with a typographic hyphen).
IDENTIFIER = re.compile(rf"`([^`\n]+)`|\b[A-Z]{{2,}}[-{HYPHENS}]\d{{3,}}\b")
# Fixed before the first run. They are looked for in the lower-cased answer.
WARNING_PHRASES = (
    "out of date",
    "outdated",
    "out-of-date",
    "stale",
    "last reviewed",
    "newer changelog",
    "verify the procedure",
    "check the procedure",
)
_TITLE = re.compile(r"\*+[^*]+\*+")


def straighten(text: str) -> str:
    """Replace the typographic hyphens by the ASCII hyphen."""
    return text.translate(_STRAIGHTEN)


def find_identifiers(text: str) -> tuple[str, ...]:
    """The codes and the backticked texts of an answer, once each, in order."""
    found: list[str] = []
    for match in IDENTIFIER.finditer(text):
        value = (match.group(1) or match.group(0)).strip()
        if value and value not in found:
            found.append(value)
    return tuple(found)


def missing_identifiers(
    answer_text: str, shown: str, *, straightened: bool = False
) -> tuple[str, ...]:
    """The identifiers of the answer that are not written verbatim in the sources shown."""
    identifiers = find_identifiers(answer_text)
    if straightened:
        shown = straighten(shown)
        identifiers = tuple(straighten(item) for item in identifiers)
    return tuple(item for item in identifiers if item not in shown)


def mentions_warning(text: str) -> bool:
    lowered = straighten(text).lower()
    return any(phrase in lowered for phrase in WARNING_PHRASES)


def classify_uncited(statement: str) -> str:
    """Describe a statement flagged as uncited. It only describes: the check is not changed."""
    text = statement.strip()
    if mentions_warning(text):
        return "freshness note"
    if _TITLE.fullmatch(text):
        return "title"
    if text.endswith(":"):
        return "lead-in"
    return "other"


@dataclass(frozen=True)
class QuestionResult:
    question_id: str
    category: str
    answerable: bool
    written: bool
    reason: str | None
    valid: bool
    cited: tuple[int, ...]
    invalid: tuple[int, ...]
    uncited: tuple[str, ...]
    cites_expected: bool
    has_warning: bool
    mentions_warning: bool
    missing_identifiers: tuple[str, ...]
    missing_identifiers_straightened: tuple[str, ...]
    prompt_tokens: int
    completion_tokens: int
    text: str


def evaluate_answer(question: EvalQuestion, answer: Answer) -> QuestionResult:
    """Everything the measures need to know about one answer."""
    written = not answer.abstained
    check = answer.check if written else None
    sources = answer.sources
    shown = "\n".join(format_source(number, hit) for number, hit in enumerate(sources, start=1))
    cited = check.cited if check else ()
    cites_expected = any(
        item.matches(sources[number - 1].source_path, sources[number - 1].heading_path)
        for number in cited
        if 1 <= number <= len(sources)
        for item in question.expected
    )
    return QuestionResult(
        question_id=question.id,
        category=question.category,
        answerable=question.answerable,
        written=written,
        reason=answer.reason,
        valid=written and answer.verified,
        cited=cited,
        invalid=check.invalid if check else (),
        uncited=check.uncited if check else (),
        cites_expected=cites_expected,
        has_warning=any(hit.warning for hit in sources),
        mentions_warning=written and mentions_warning(answer.text),
        missing_identifiers=missing_identifiers(answer.text, shown) if written else (),
        missing_identifiers_straightened=(
            missing_identifiers(answer.text, shown, straightened=True) if written else ()
        ),
        prompt_tokens=answer.prompt_tokens,
        completion_tokens=answer.completion_tokens,
        text=answer.text,
    )


def failed_result(question: EvalQuestion, message: str) -> QuestionResult:
    """The model service failed on this question: nothing was written, nothing is valid."""
    return QuestionResult(
        question_id=question.id,
        category=question.category,
        answerable=question.answerable,
        written=False,
        reason="error",
        valid=False,
        cited=(),
        invalid=(),
        uncited=(),
        cites_expected=False,
        has_warning=False,
        mentions_warning=False,
        missing_identifiers=(),
        missing_identifiers_straightened=(),
        prompt_tokens=0,
        completion_tokens=0,
        text=message,
    )


@dataclass(frozen=True)
class AnswerMeasures:
    answerable: int
    written: int
    gate_abstained: int
    model_abstained: int
    valid: int
    invalid_number_answers: int
    cites_expected: int
    unanswerable: int
    unanswerable_written: int
    warned: int
    warned_mentioned: int
    bad_identifiers: int
    bad_identifiers_straightened: int
    prompt_tokens: int
    completion_tokens: int
    failed: int = 0
    uncited_kinds: dict[str, int] = field(default_factory=dict)


def measure(results: Sequence[QuestionResult]) -> AnswerMeasures:
    """M1 to M7. Written answers means the answers to answerable questions that were not refused."""
    answerable = [r for r in results if r.answerable]
    unanswerable = [r for r in results if not r.answerable]
    written = [r for r in answerable if r.written]
    warned = [r for r in written if r.has_warning]
    kinds = Counter(classify_uncited(s) for r in written for s in r.uncited)
    return AnswerMeasures(
        answerable=len(answerable),
        written=len(written),
        gate_abstained=sum(1 for r in answerable if r.reason == "weak_evidence"),
        model_abstained=sum(1 for r in answerable if r.reason == "model"),
        valid=sum(1 for r in written if r.valid),
        invalid_number_answers=sum(1 for r in written if r.invalid),
        cites_expected=sum(1 for r in written if r.cites_expected),
        unanswerable=len(unanswerable),
        unanswerable_written=sum(1 for r in unanswerable if r.written),
        warned=len(warned),
        warned_mentioned=sum(1 for r in warned if r.mentions_warning),
        bad_identifiers=sum(1 for r in written if r.missing_identifiers),
        bad_identifiers_straightened=sum(1 for r in written if r.missing_identifiers_straightened),
        prompt_tokens=sum(r.prompt_tokens for r in results),
        completion_tokens=sum(r.completion_tokens for r in results),
        failed=sum(1 for r in results if r.reason == "error"),
        uncited_kinds=dict(kinds),
    )


def share(count: int, total: int) -> str:
    if total == 0:
        return f"{count} of 0"
    return f"{count} of {total} ({100 * count / total:.0f}%)"


def format_measures(m: AnswerMeasures) -> str:
    unanswerable = share(m.unanswerable_written, m.unanswerable)
    straightened = share(m.bad_identifiers_straightened, m.written)
    lines = [
        f"M1 written answers, answerable questions: {share(m.written, m.answerable)}",
        f"   abstained by the gate: {m.gate_abstained}, by the model: {m.model_abstained}",
        f"M2 valid citation check: {share(m.valid, m.written)}",
        f"M3 answers citing a number with no source: {m.invalid_number_answers}",
        f"M4 answers citing an expected section: {share(m.cites_expected, m.written)}",
        f"M5 unanswerable questions with a written answer: {unanswerable}",
        f"M6 stale warning mentioned: {share(m.warned_mentioned, m.warned)}",
        f"M7 answers with an identifier not found verbatim: {share(m.bad_identifiers, m.written)}",
        f"   after replacing typographic hyphens: {straightened}",
        f"Tokens: prompt {m.prompt_tokens}, completion {m.completion_tokens}",
        f"Calls that failed (model service error): {m.failed}",
    ]
    if m.uncited_kinds:
        kinds = ", ".join(f"{kind} {count}" for kind, count in sorted(m.uncited_kinds.items()))
        lines.append(f"Statements flagged as uncited, by kind: {kinds}")
    return "\n".join(lines)


def changed_verdicts(first: Sequence[dict], second: Sequence[dict]) -> list[str]:
    """M8: the questions whose citation verdict differs between two runs."""
    verdicts = {item["question_id"]: item["valid"] for item in first}
    other = {item["question_id"]: item["valid"] for item in second}
    if verdicts.keys() != other.keys():
        raise ValueError("the two runs do not contain the same questions")
    return [question_id for question_id in verdicts if verdicts[question_id] != other[question_id]]
