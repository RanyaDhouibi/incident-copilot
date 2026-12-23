"""Loads the models once, so that the first request does not pay for it.

Used when the API starts (PRELOAD_MODELS=true) and when the Docker image is built, where it
downloads the models into the cache so that the container starts without network.
"""

import logging
import time

from copilot.core.config import get_settings
from copilot.core.logging import setup_logging
from copilot.providers.factory import get_embedding_provider, get_reranker

logger = logging.getLogger(__name__)


def warm_up() -> list[tuple[str, float]]:
    """Load the embedding model and the reranker and run one tiny call on each.

    Returns the name of each model and the seconds it took.
    """
    timings = []
    started = time.perf_counter()
    embedder = get_embedding_provider()
    embedder.embed_query("warm up")
    timings.append((embedder.name, time.perf_counter() - started))
    started = time.perf_counter()
    reranker = get_reranker()
    reranker.score("warm up", ["warm up"])
    timings.append((reranker.name, time.perf_counter() - started))
    for name, seconds in timings:
        logger.info("Model %s ready in %.1f s", name, seconds)
    return timings


if __name__ == "__main__":
    setup_logging(get_settings().log_level)
    warm_up()
