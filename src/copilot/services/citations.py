"""Checks the citations of a generated answer against the sources it was given."""

import re
from dataclasses import dataclass

from copilot.services.prompting import NO_ANSWER_MARKER

# [1], [2][3] and [1, 2] are accepted.
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# A sentence ends at . ! ? followed by a space, unless a citation follows ("pod. [1]").
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?!\[)")
LIST_PREFIX = re.compile(r"^\s*(?:\d+[.)]|[-*])\s+")
# Shorter statements ("Steps:") are headings, not claims, and need no citation.
MIN_WORDS = 4


@dataclass(frozen=True)
class AnswerCheck:
    abstained: bool
    cited: tuple[int, ...]
    invalid: tuple[int, ...]
    uncited: tuple[str, ...]
    mixed_abstention: bool

    @property
    def is_valid(self) -> bool:
        """A clean abstention, or a cited answer with no invalid or missing citation."""
        if self.abstained:
            return True
        return (
            bool(self.cited) and not self.invalid and not self.uncited and not self.mixed_abstention
        )


def split_statements(text: str) -> list[str]:
    """Lines, then sentences, with list bullets and numbers removed."""
    statements: list[str] = []
    for line in text.splitlines():
        line = LIST_PREFIX.sub("", line).strip()
        if line:
            statements.extend(part.strip() for part in SENTENCE_END.split(line) if part.strip())
    return statements


def verify_answer(text: str, source_count: int) -> AnswerCheck:
    """Check that the citations exist and that every claim carries one.

    It does NOT check that a cited source really supports the sentence.
    """
    if text.strip() == NO_ANSWER_MARKER:
        return AnswerCheck(True, (), (), (), False)
    numbers = sorted(
        {int(number) for group in CITATION.findall(text) for number in re.findall(r"\d+", group)}
    )
    invalid = tuple(number for number in numbers if not 1 <= number <= source_count)
    uncited = tuple(
        statement
        for statement in split_statements(text)
        if not CITATION.search(statement) and len(re.findall(r"\w+", statement)) >= MIN_WORDS
    )
    return AnswerCheck(False, tuple(numbers), invalid, uncited, NO_ANSWER_MARKER in text)
