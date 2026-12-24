import hashlib
import math
import os
import re
from typing import Protocol

TOKEN = re.compile(r"[a-z0-9]+")
# Some models expect an instruction before a question (not before a passage), and fastembed
# does not add it.
QUERY_INSTRUCTIONS = {
    "snowflake/snowflake-arctic-embed-m": (
        "Represent this sentence for searching relevant passages: "
    ),
}


class EmbeddingProvider(Protocol):
    """Turns texts into vectors. Real and fake implementations share this interface."""

    @property
    def name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FakeEmbeddingProvider:
    """Deterministic embeddings built by hashing words: no model, no network.

    Two texts that share words get vectors pointing in similar directions, which
    is enough to test the whole search pipeline without downloading a model.
    """

    def __init__(self, dimension: int = 768) -> None:
        self._dimension = dimension

    @property
    def name(self) -> str:
        return f"fake-hash-{self._dimension}"

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self._dimension
        for token in TOKEN.findall(text.lower()):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self._dimension
            vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            # A text without words still gets a valid unit vector.
            vector[0] = 1.0
            return vector
        return [value / norm for value in vector]


class FastEmbedProvider:
    """Local embeddings with fastembed (ONNX runtime, no PyTorch).

    The model is downloaded the first time it is used, then kept in cache_dir.
    Documents and queries go through separate methods because some models treat
    a question and a passage differently.
    """

    def __init__(self, model_name: str, cache_dir: str | None = None) -> None:
        # Imported here because loading fastembed takes a second or two.
        from fastembed import TextEmbedding

        self._name = model_name
        self._model = TextEmbedding(
            model_name=model_name,
            cache_dir=os.path.expanduser(cache_dir) if cache_dir else None,
        )
        self._dimension = len(self.embed_query("dimension probe"))

    @property
    def name(self) -> str:
        return self._name

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [[float(value) for value in vector] for vector in self._model.passage_embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        instruction = QUERY_INSTRUCTIONS.get(self._name, "")
        vectors = list(self._model.query_embed(instruction + text))
        return [float(value) for value in vectors[0]]
