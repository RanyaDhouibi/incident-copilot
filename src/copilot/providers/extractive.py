"""An answer writer that is not a language model: it copies sentences from the sources.

It gives the demo and the tests of the pipeline a verifiable answer without any model.
Nothing is generated: each line is the first sentence of a source, followed by its number.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from copilot.providers.llm import LLMMessage, LLMResponse, count_words

# Same marker as copilot.services.prompting.NO_ANSWER_MARKER; a test keeps them equal.
NO_ANSWER = "NO_ANSWER"
MAX_SOURCES = 3
MAX_SENTENCE = 200
MIN_WORDS = 4
WARNING_PREFIX = "WARNING (may be out of date):"
QUESTION_SEPARATOR = "\n\n---\nQuestion:"

SOURCE_BLOCK = re.compile(r"<source>\n(.*?)\n</source>", re.DOTALL)
HEADER = re.compile(r"^\[(\d+)\] ")
LIST_MARK = re.compile(r"^(?:\d+[.)]|[-*])\s+")
FIRST_SENTENCE = re.compile(r"(.+?[.!?])(?:\s|$)")


@dataclass(frozen=True)
class ParsedSource:
    number: int
    warned: bool
    sentence: str


def shorten(sentence: str) -> str:
    if len(sentence) <= MAX_SENTENCE:
        return sentence
    return sentence[:MAX_SENTENCE].rsplit(" ", 1)[0] + "..."


def first_sentence(lines: list[str]) -> str:
    """The first sentence of the first line that is not a heading and is long enough."""
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        line = LIST_MARK.sub("", line)
        if len(line.split()) < MIN_WORDS:
            continue
        match = FIRST_SENTENCE.match(line)
        return shorten(match.group(1) if match else line)
    return ""


def parse_sources(text: str) -> list[ParsedSource]:
    parsed = []
    for block in SOURCE_BLOCK.findall(text):
        lines = block.split("\n")
        header = HEADER.match(lines[0])
        if header is None:
            continue
        body = lines[1:]
        warned = bool(body) and body[0].startswith(WARNING_PREFIX)
        sentence = first_sentence(body[1:] if warned else body)
        if sentence:
            parsed.append(ParsedSource(int(header.group(1)), warned, sentence))
    return parsed


def extract_answer(user_text: str) -> str:
    """Only the part before the question is read: the question cannot add a source."""
    sources = parse_sources(user_text.split(QUESTION_SEPARATOR, 1)[0])[:MAX_SOURCES]
    if not sources:
        return NO_ANSWER
    lines = [f"- {item.sentence} [{item.number}]" for item in sources]
    warned = [item.number for item in sources if item.warned]
    if warned:
        marks = "".join(f"[{number}]" for number in warned)
        lines.append(f"Check the procedure before applying it: it may be out of date {marks}.")
    return "\n".join(lines)


class ExtractiveLLM:
    """Answers with the first sentence of the top sources, each with its number."""

    name = "extractive"

    def complete(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        if not messages:
            raise ValueError("at least one message is required")
        user = next(
            (message.content for message in reversed(messages) if message.role == "user"), ""
        )
        text = extract_answer(user)
        prompt_tokens = sum(count_words(message.content) for message in messages)
        return LLMResponse(text, self.name, prompt_tokens, count_words(text))
