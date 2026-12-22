import re
from collections.abc import Iterable


def extract_services(text: str, known: Iterable[str]) -> list[str]:
    """The services named in a text, among the known ones.

    A name matches as a whole word and its hyphen may also be written as a space
    ("payments api"). A part of a name ("payments") or a longer identifier ("payments-api-v2")
    is not a match.
    """
    found: list[str] = []
    for name in known:
        pattern = r"(?<![\w-])" + re.escape(name).replace(r"\-", r"[-\s]") + r"(?![\w-])"
        if re.search(pattern, text, re.IGNORECASE):
            found.append(name)
    return found
