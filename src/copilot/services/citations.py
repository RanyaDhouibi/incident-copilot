"""Checks the citations of a generated answer against the sources it was given."""

import re
from dataclasses import dataclass

from copilot.services.prompting import NO_ANSWER_MARKER

# [1], [2][3] and [1, 2] are accepted.
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# A sentence ends at . ! ? followed by a space, unless a citation follows ("pod. [1]").
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?!\[)")
LIST_PREFIX = re.compile(r"^\s*(?:\d+[.)]|[-*])\s+")
# Some models write 【1】 (or 【1†source】) for [1], and non-breaking hyphens inside codes.
WIDE_CITATION = re.compile(r"【\s*(\d+(?:\s*,\s*\d+)*)\s*(?:†[^】]*)?】")
ODD_HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-"})
ONLY_CITATIONS = re.compile(r"^(?:\[\d+(?:\s*,\s*\d+)*\][\s.]*)+$")
TITLE = re.compile(r"^(?:#{1,6}\s.*|\*\*[^*]+(?<![.!?])\*\*)$")
# Shorter statements ("Steps:") are headings, not claims, and need no citation.
MIN_WORDS = 4


@dataclass(frozen=True)
class AnswerCheck:
    abstained: bool
    cited: tuple[int, ...]
    invalid: tuple[int, ...]
    uncited: tuple[str, ...]
    mixed_abstention: bool
    foreign_links: tuple[str, ...] = ()

    @property
    def is_valid(self) -> bool:
        """A clean abstention, or a cited answer with no invalid or missing citation.

        A link that is in none of the sources also makes an answer invalid: it could carry
        data out of the system.
        """
        if self.abstained:
            return True
        return (
            bool(self.cited)
            and not self.invalid
            and not self.uncited
            and not self.mixed_abstention
            and not self.foreign_links
        )


URL = re.compile(r"https?://[^\s)\]>\x22\x27]+")


def find_foreign_links(text: str, source_text: str) -> tuple[str, ...]:
    """The links of the answer that appear in none of the sources."""
    links = {url.rstrip(".,;:!?") for url in URL.findall(text)}
    return tuple(sorted(url for url in links if url not in source_text))


def normalise_output(text: str) -> str:
    """Write citations and hyphens the usual way, without touching the words."""
    return WIDE_CITATION.sub(r"[\1]", text).translate(ODD_HYPHENS)


def split_blocks(text: str) -> list[tuple[str, bool]]:
    """Non-empty lines and whole code blocks, as (text, is_code).

    A line that holds only citations belongs to what comes before it.
    """
    blocks: list[tuple[str, bool]] = []
    code: list[str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            if code is None:
                code = []
            else:
                blocks.append(("\n".join(code), True))
                code = None
        elif code is not None:
            code.append(line)
        elif line and ONLY_CITATIONS.match(line) and blocks:
            before, is_code = blocks[-1]
            blocks[-1] = (f"{before} {line}", is_code)
        elif line:
            blocks.append((line, False))
    if code:
        blocks.append(("\n".join(code), True))
    return blocks


def split_statements(text: str) -> list[str]:
    """The claims of an answer, each of which needs a citation.

    Titles and lines that announce what follows are not claims. A code block is a claim of its
    own, unless the line just before it or just after it carries a citation.
    """
    blocks = split_blocks(text)
    statements: list[str] = []
    for index, (block, is_code) in enumerate(blocks):
        if is_code:
            around = blocks[max(index - 1, 0) : index + 2]
            if block and not any(CITATION.search(other) for other, _ in around):
                statements.append(f"Code without citation: {block}")
            continue
        line = LIST_PREFIX.sub("", block).strip()
        announces = line.rstrip("*_ ").endswith(":") and index + 1 < len(blocks)
        if not line or announces or TITLE.match(line):
            continue
        statements.extend(part.strip() for part in SENTENCE_END.split(line) if part.strip())
    return statements


def verify_answer(text: str, source_count: int, source_text: str | None = None) -> AnswerCheck:
    """Check that the citations exist and that every claim carries one.

    With `source_text` (what the model was shown), it also finds the links that are in none of
    the sources. It does NOT check that a cited source really supports the sentence.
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
    foreign = find_foreign_links(text, source_text) if source_text is not None else ()
    return AnswerCheck(False, tuple(numbers), invalid, uncited, NO_ANSWER_MARKER in text, foreign)
