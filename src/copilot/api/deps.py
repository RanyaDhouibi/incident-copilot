from copilot.providers.embeddings import EmbeddingProvider
from copilot.providers.factory import get_embedding_provider, get_llm, get_reranker
from copilot.providers.llm import LLMProvider
from copilot.providers.rerankers import Reranker
from copilot.services.answering import ABSTENTION_THRESHOLD


def get_provider() -> EmbeddingProvider:
    """FastAPI dependency: the embedding provider. Tests replace it with a fake."""
    return get_embedding_provider()


def get_reranker_provider() -> Reranker:
    """FastAPI dependency: the reranker behind the abstention gate."""
    return get_reranker()


def get_llm_provider() -> LLMProvider:
    """FastAPI dependency: the language model. Tests replace it with a scripted mock."""
    return get_llm()


def get_abstention_threshold() -> float:
    """FastAPI dependency: the evidence threshold. Tests raise it to trigger the gate."""
    return ABSTENTION_THRESHOLD
