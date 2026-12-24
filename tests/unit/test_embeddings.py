import math

from copilot.providers.embeddings import EmbeddingProvider, FakeEmbeddingProvider


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_the_fake_provider_has_the_requested_dimension() -> None:
    provider = FakeEmbeddingProvider(dimension=384)
    assert provider.dimension == 384
    assert len(provider.embed_query("anything")) == 384


def test_vectors_have_unit_length() -> None:
    vector = FakeEmbeddingProvider().embed_query("database pool exhausted")
    assert math.isclose(dot(vector, vector), 1.0, rel_tol=1e-9)


def test_the_same_text_always_gives_the_same_vector() -> None:
    first = FakeEmbeddingProvider().embed_query("PAY-5021 pool")
    second = FakeEmbeddingProvider().embed_query("PAY-5021 pool")
    assert first == second


def test_texts_sharing_words_are_closer_than_unrelated_texts() -> None:
    base, similar, unrelated = FakeEmbeddingProvider().embed_documents(
        [
            "payments api database pool exhausted",
            "database pool exhausted in payments api",
            "email provider rate limit",
        ]
    )
    assert dot(base, similar) > 0.5 > abs(dot(base, unrelated))


def test_a_batch_gives_the_same_vectors_as_single_calls() -> None:
    provider = FakeEmbeddingProvider()
    texts = ["first text", "second text"]
    assert provider.embed_documents(texts) == [provider.embed_query(text) for text in texts]


def test_a_text_without_words_still_gets_a_unit_vector() -> None:
    provider = FakeEmbeddingProvider()
    for text in ("", "!!!"):
        vector = provider.embed_query(text)
        assert math.isclose(dot(vector, vector), 1.0)


def test_the_fake_provider_follows_the_provider_interface() -> None:
    provider: EmbeddingProvider = FakeEmbeddingProvider()
    assert provider.dimension == 768


def test_the_provider_name_identifies_the_model_and_the_dimension() -> None:
    assert FakeEmbeddingProvider(dimension=384).name == "fake-hash-384"
