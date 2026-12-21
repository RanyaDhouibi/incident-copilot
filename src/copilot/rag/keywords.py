import re

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def build_tsquery(text: str) -> str:
    """Turn a question into a full text query for PostgreSQL.

    Every word is optional (OR), so a long question still finds chunks that share only some
    of its words. Each word is quoted, so that an error code such as PAY-5034 stays one term.
    The words are restricted to letters, digits, `_` and `-`: nothing can break the syntax.
    Returns an empty string when the text holds no usable word.
    """
    words: dict[str, None] = {}
    for token in TOKEN.findall(text):
        words.setdefault(token.lower(), None)
    return " | ".join(f"'{word}'" for word in words)


CODE = re.compile(r"\b[A-Z]{2,5}-\d{3,4}\b(?!-\d)", re.IGNORECASE)


def extract_codes(text: str) -> list[str]:
    """The error codes written in a text (PAY-5034, AUTH-4012...), upper-cased, without repeats.

    The pattern is the one used to tag the chunks at ingestion. An incident id such as
    PM-2026-031 is not a code: the lookahead refuses a hyphen followed by a digit.
    """
    codes: dict[str, None] = {}
    for match in CODE.findall(text):
        codes.setdefault(match.upper(), None)
    return list(codes)
