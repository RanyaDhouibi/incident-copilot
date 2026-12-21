from copilot.providers.embeddings import EmbeddingProvider
from copilot.providers.factory import get_embedding_provider


def get_provider() -> EmbeddingProvider:
    """FastAPI dependency: the embedding provider. Tests replace it with a fake."""
    return get_embedding_provider()
