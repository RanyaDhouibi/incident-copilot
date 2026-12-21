from collections.abc import Callable, Sequence


def cap_per_document[T](items: Sequence[T], key: Callable[[T], str], maximum: int) -> list[T]:
    """Keep at most `maximum` items per document, in the original order."""
    if maximum < 1:
        raise ValueError("the cap per document must be at least 1")
    counts: dict[str, int] = {}
    kept: list[T] = []
    for item in items:
        document = key(item)
        if counts.get(document, 0) >= maximum:
            continue
        counts[document] = counts.get(document, 0) + 1
        kept.append(item)
    return kept
