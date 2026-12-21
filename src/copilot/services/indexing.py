from sqlalchemy.orm import Session

from copilot.db.models import EMBEDDING_DIM
from copilot.providers.embeddings import EmbeddingProvider
from copilot.rag.embedding_text import embedding_text
from copilot.repositories.chunks import ChunkRepository


class IndexingService:
    """Computes and stores the embeddings of the chunks that do not have one yet.

    Only chunks of current document versions are indexed: old versions are kept
    for history but are never searched. Like the ingestion service, it never
    commits: the caller owns the transaction.
    """

    def __init__(self, session: Session, provider: EmbeddingProvider, batch_size: int = 32) -> None:
        self.session = session
        self.provider = provider
        self.batch_size = batch_size
        self.chunks = ChunkRepository(session)

    def index_missing(self) -> int:
        """Embed every chunk that has no embedding yet. Returns how many were embedded."""
        if self.provider.dimension != EMBEDDING_DIM:
            raise ValueError(
                f"the provider produces {self.provider.dimension} numbers per text, "
                f"but the database column holds {EMBEDDING_DIM}"
            )
        total = 0
        while True:
            batch = self.chunks.list_unembedded(self.batch_size)
            if not batch:
                return total
            texts = [
                embedding_text(chunk.heading_path, chunk.content, chunk.meta) for chunk in batch
            ]
            vectors = self.provider.embed_documents(texts)
            for chunk, vector in zip(batch, vectors, strict=True):
                chunk.embedding = vector
                # Remember which model made the vector: mixing models would break the search.
                chunk.meta = {**chunk.meta, "embedding_model": self.provider.name}
            self.session.flush()
            total += len(batch)

    def rebuild(self) -> int:
        """Forget every embedding and compute them again, after the embedded text changed."""
        self.chunks.clear_embeddings()
        return self.index_missing()
