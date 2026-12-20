import math
import os

import pytest

from copilot.core.config import get_settings
from copilot.db.models import EMBEDDING_DIM
from copilot.providers.embeddings import FastEmbedProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("RUN_MODEL_TESTS"),
    reason="downloads a model: set RUN_MODEL_TESTS=1 to run these tests",
)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


@pytest.fixture(scope="module")
def provider() -> FastEmbedProvider:
    settings = get_settings()
    return FastEmbedProvider(settings.embedding_model, settings.embedding_cache_dir)


def test_the_dimension_matches_the_database_column(provider: FastEmbedProvider) -> None:
    assert provider.dimension == EMBEDDING_DIM


def test_related_passages_are_closer_than_unrelated_ones(provider: FastEmbedProvider) -> None:
    pool, connections, email = provider.embed_documents(
        [
            "The database connection pool is exhausted.",
            "Too many connections are open on the database.",
            "The email provider limits how fast messages are sent.",
        ]
    )
    assert cosine(pool, connections) > cosine(pool, email)


def test_a_question_is_closest_to_the_passage_that_answers_it(provider: FastEmbedProvider) -> None:
    passages = [
        "Roll back the deployment if the errors started after a release.",
        "Rotate the API key stored in the secrets manager.",
    ]
    vectors = provider.embed_documents(passages)
    question = provider.embed_query("What should I do when errors appear right after a deploy?")
    assert cosine(question, vectors[0]) > cosine(question, vectors[1])
