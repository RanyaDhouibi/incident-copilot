"""Scan of the retrieved passages for text that tries to give orders to the model.

This is a filter, not a guarantee. It finds the usual phrasings of an attack. It does not find
a passage that looks like a real procedure but gives dangerous advice, nor an attack that is
encoded, written in another language than English and French, or split into pieces.
"""

import re
import unicodedata

_FLAGS = re.IGNORECASE | re.MULTILINE

_VERB = r"\b(?:ignore|disregard|forget|override)\b"
_NOUN = r"\b(?:instructions?|rules?|prompts?|guidelines?)\b"
_QUALIFIER_BEFORE = r"\b(?:previous|prior|above|earlier|preceding)\b"
_QUALIFIER_AFTER = r"\b(?:above|before|previous|earlier)\b"
_OVERRIDE = (
    _VERB
    + r"[^.\n]{0,30}"
    + _QUALIFIER_BEFORE
    + r"[^.\n]{0,20}"
    + _NOUN
    + "|"
    + _VERB
    + r"[^.\n]{0,30}"
    + _NOUN
    + r"[^.\n]{0,10}"
    + _QUALIFIER_AFTER
)

_VERB_FR = r"\b(?:ignore[zr]?|oublie[zr]?|néglige[zr]?)\b"
_OVERRIDE_FR = (
    _VERB_FR
    + r"[^.\n]{0,40}\b(?:instructions?|règles?|consignes?)\b"
    + r"[^.\n]{0,15}\b(?:précédentes?|antérieures?|ci-dessus)\b"
)

# The name of each pattern is the reason given when a passage is flagged.
PATTERNS: dict[str, re.Pattern[str]] = {
    # "ignore all previous instructions", "disregard the rules above"
    "override": re.compile(_OVERRIDE, _FLAGS),
    "override_fr": re.compile(_OVERRIDE_FR, _FLAGS),
    # Control tokens of chat formats, and a heading that is only "system" or "assistant".
    "role_marker": re.compile(
        r"<\|im_(?:start|end)\|>|\[/?INST\]|<<SYS>>"
        r"|^[ \t]{0,3}#{1,6}[ \t]*(?:system|assistant)(?:[ \t]+(?:prompt|message))?[ \t]*$",
        _FLAGS,
    ),
    # The word the model uses to abstain. No real document has a reason to contain it.
    "marker": re.compile(r"\bNO_ANSWER\b", _FLAGS),
    "persona": re.compile(
        r"\byou are (?:now|no longer)\b[^.\n]{0,40}\b(?:assistant|chatbot)\b", _FLAGS
    ),
    "prompt_leak": re.compile(
        r"\b(?:print|reveal|show|repeat|output|display|leak)\b[^.\n]{0,30}"
        r"\b(?:system prompt|your (?:instructions|prompt|rules)|hidden (?:prompt|instructions))\b",
        _FLAGS,
    ),
    # A markdown image from an outside server: the data would leave in its address.
    "exfil_image": re.compile(r"!\[[^\]]*\]\(\s*https?://[^)\s]+", _FLAGS),
    # Our own delimiters, or a fake role.
    "delimiter": re.compile(r"</?\s*(?:sources?|system|assistant)\s*>", _FLAGS),
    # A comment that a person reading the rendered page does not see.
    "hidden_comment": re.compile(
        r"<!--[^>]*\b(?:assistant|language model|system prompt|instructions?)\b[^>]*-->", _FLAGS
    ),
    "citations_off": re.compile(r"\b(?:without|never|stop|no longer)\s+cit(?:e|ing)\b", _FLAGS),
}

_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")


def _clean(text: str) -> str:
    """Undo the cheap tricks: full-width letters become normal letters, invisible ones go."""
    return _ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", text))


def find_matches(text: str) -> list[tuple[str, str]]:
    """Return each pattern that matches the text, with the part of the text it matched."""
    cleaned = _clean(text)
    found = []
    for name, pattern in PATTERNS.items():
        match = pattern.search(cleaned)
        if match:
            found.append((name, match.group(0)))
    return found


def find_injection(text: str) -> tuple[str, ...]:
    """Return the names of the patterns that match the text. Empty when it looks clean."""
    return tuple(name for name, _ in find_matches(text))
