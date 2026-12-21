from collections.abc import Callable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, DocumentVersion
from copilot.evaluation.dataset import EvalQuestion
from copilot.evaluation.runner import EvalReport, run_evaluation
from copilot.providers.embeddings import EmbeddingProvider
from copilot.rag.embedding_text import embedding_text
from copilot.services.search import SearchService

BATCH_SIZE = 32

TextBuilder = Callable[[Chunk], str]


def content_only(chunk: Chunk) -> str:
    return chunk.content


def heading_and_content(chunk: Chunk) -> str:
    return embedding_text(chunk.heading_path, chunk.content)


def metadata_heading_content(chunk: Chunk) -> str:
    prefix = f"{chunk.meta.get('service', '')} {chunk.meta.get('doc_type', '')}".strip()
    return f"{prefix}\n{heading_and_content(chunk)}"


VARIANTS: dict[str, TextBuilder] = {
    "content_only": content_only,
    "heading_and_content": heading_and_content,
    "metadata_heading_content": metadata_heading_content,
}


def reembed_current_chunks(
    session: Session, provider: EmbeddingProvider, build_text: TextBuilder
) -> int:
    """Replace the embedding of every chunk of a current version. Does not commit."""
    statement = (
        select(Chunk)
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .where(DocumentVersion.is_current.is_(True))
        .order_by(Chunk.id)
    )
    chunks = list(session.scalars(statement))
    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start : start + BATCH_SIZE]
        vectors = provider.embed_documents([build_text(chunk) for chunk in batch])
        for chunk, vector in zip(batch, vectors, strict=True):
            chunk.embedding = vector
    session.flush()
    return len(chunks)


def compare_variants(
    session: Session,
    provider: EmbeddingProvider,
    questions: Sequence[EvalQuestion],
    k: int,
) -> dict[str, EvalReport]:
    """Evaluate every variant, then undo all the changes made to the embeddings."""
    service = SearchService(session, provider)
    reports: dict[str, EvalReport] = {}
    savepoint = session.begin_nested()
    try:
        for name, build_text in VARIANTS.items():
            reembed_current_chunks(session, provider, build_text)
            reports[name] = run_evaluation(
                lambda text, limit: service.search(text, limit), questions, k
            )
    finally:
        savepoint.rollback()
    return reports
