import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

DEFAULT_RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
WORD = re.compile(r"[a-z0-9]+")


class Reranker(Protocol):
    """Scores passages against a question. A higher score means a better answer."""

    name: str

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """One score per passage, in the same order as `passages`."""
        ...


class FakeReranker:
    """A deterministic stand-in for tests: the share of the question's words found in a passage."""

    name = "fake-overlap"

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        wanted = set(WORD.findall(query.lower()))
        if not wanted:
            return [0.0 for _ in passages]
        return [len(wanted & set(WORD.findall(text.lower()))) / len(wanted) for text in passages]


class FastEmbedReranker:
    """A cross-encoder: it reads the question and a passage together, which is more precise
    than comparing two vectors computed separately. The model is loaded on first use."""

    def __init__(
        self, model_name: str = DEFAULT_RERANK_MODEL, cache_dir: str | None = None
    ) -> None:
        self.name = model_name
        self.cache_dir = str(Path(cache_dir).expanduser()) if cache_dir else None
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            self._model = TextCrossEncoder(model_name=self.name, cache_dir=self.cache_dir)
        return self._model

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        return [float(value) for value in self._load().rerank(query, list(passages))]
