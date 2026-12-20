import re
from dataclasses import dataclass, field
from typing import Any

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
PATH_SEPARATOR = " > "
PREAMBLE_TITLE = "(introduction)"

Section = tuple[tuple[str, ...], list[str]]


@dataclass(frozen=True)
class ChunkDraft:
    """A chunk before it is stored: the output of the chunking step."""

    heading_path: str
    content: str
    position: int
    meta: dict[str, Any] = field(default_factory=dict)


def chunk_markdown(body: str) -> list[ChunkDraft]:
    """Cut a Markdown body into one chunk per heading that has text of its own.

    A heading without text of its own (a title that only contains sub-headings)
    gives no chunk. As a result, a runbook symptom is cut at its "Diagnosis" and
    "Mitigation" sub-sections, while a short section such as "Overview" stays whole.
    The numbered steps of a section are never separated from each other.
    """
    drafts: list[ChunkDraft] = []
    for path, lines in _split_by_headings(body):
        content = "\n".join(lines).strip()
        if content:
            drafts.append(
                ChunkDraft(
                    heading_path=PATH_SEPARATOR.join(path),
                    content=content,
                    position=len(drafts),
                )
            )
    return drafts


def _split_by_headings(body: str) -> list[Section]:
    sections: list[Section] = [((PREAMBLE_TITLE,), [])]
    stack: list[tuple[int, str]] = []
    in_fence = False
    for line in body.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
        match = None if in_fence else HEADING.match(line)
        if match is None:
            sections[-1][1].append(line)
            continue
        level, title = len(match.group(1)), match.group(2)
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        sections.append((tuple(text for _, text in stack), []))
    return sections
