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
