"""E16: would a larger embedding model find more of the expected chunks?

The vectors of each model are computed and ranked in memory, so the database is not modified.
The search itself is the `codes` mode of the application, unchanged.
Run before the change it led to: to reproduce, check out the commit that added this script.
"""

from pathlib import Path

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from copilot.core.config import get_settings
from copilot.db.models import Chunk, Document, DocumentVersion
from copilot.db.session import get_engine
from copilot.evaluation.dataset import load_questions
from copilot.evaluation.report import format_report, overall_summary
from copilot.evaluation.runner import EvalReport, run_evaluation
from copilot.providers.embeddings import FastEmbedProvider
from copilot.providers.factory import get_embedding_provider
from copilot.rag.embedding_text import embedding_text
from copilot.repositories.chunks import ChunkRepository, SimilarChunk
from copilot.services.search import SearchService

K = 5
# Some models expect this instruction before a question; fastembed does not add it.
INSTRUCTION = "Represent this sentence for searching relevant passages: "
CURRENT = "BAAI/bge-small-en-v1.5"
# Name of the model: instruction put before a question. Ordered from the smallest to the largest.
CANDIDATE_MODELS = {
    "BAAI/bge-base-en-v1.5": "",
    "snowflake/snowflake-arctic-embed-m": INSTRUCTION,
}
SEEN = ["questions.yaml", "sealed-e14.yaml", "sealed-e15.yaml"]
SEALED = "sealed-e16.yaml"


class Instructed:
    """The same model, with an instruction before each question."""

    def __init__(self, provider, instruction):
        self.provider = provider
        self.instruction = instruction

    def embed_query(self, text):
        return self.provider.embed_query(self.instruction + text)


class MemoryChunks(ChunkRepository):
    """Ranks the chunks of the database with vectors kept in memory."""

    def __init__(self, session, provider):
        super().__init__(session)
        statement = (
            select(Chunk, Document.source_path)
            .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
            .join(Document, DocumentVersion.document_id == Document.id)
            .where(DocumentVersion.is_current.is_(True))
            .order_by(Chunk.id)
        )
        self.rows = [(chunk, source) for chunk, source in session.execute(statement)]
        texts = [embedding_text(c.heading_path, c.content, c.meta) for c, _ in self.rows]
        self.vectors = [unit(vector) for vector in provider.embed_documents(texts)]

    def search_similar(self, query_vector, limit=5, service=None, tsquery=None, doc_type=None):
        assert service is None and doc_type is None, "filters are not used by the evaluation"
        allowed = None
        if tsquery:
            query = func.to_tsquery(literal_column("'english'"), tsquery)
            allowed = set(self.session.scalars(select(Chunk.id).where(Chunk.tsv.op("@@")(query))))
        query_unit = unit(query_vector)
        found = [
            SimilarChunk(chunk, source, sum(a * b for a, b in zip(query_unit, vector, strict=True)))
            for (chunk, source), vector in zip(self.rows, self.vectors, strict=True)
            if allowed is None or chunk.id in allowed
        ]
        return sorted(found, key=lambda item: -item.score)[:limit]


def unit(vector):
    norm = sum(value * value for value in vector) ** 0.5
    return [value / norm for value in vector]


def measure(service, files):
    """One report over the questions of several files."""
    results = []
    for name in files:
        questions = load_questions(Path("data/eval") / name)
        search = lambda text, limit: service.search(text, limit, mode="codes")  # noqa: E731
        results += run_evaluation(search, questions, K).results
    return EvalReport(k=K, results=tuple(results))


def line(name, summary):
    return f"{name:<36}{summary.recall:>7.2f}{summary.mrr:>7.2f}{summary.hit_rate:>7.2f}"


def main():
    header = f"{'model':<36}{'recall':>7}{'mrr':>7}{'hit':>7}"
    cache = str(Path(get_settings().embedding_cache_dir).expanduser())
    with Session(get_engine()) as session:

        def in_memory(name, instruction):
            provider = FastEmbedProvider(name, cache)
            service = SearchService(session, Instructed(provider, instruction))
            service.chunks = MemoryChunks(session, provider)
            return service

        application = SearchService(session, get_embedding_provider())
        current = in_memory(CURRENT, "")
        services = {CURRENT: current}
        seen = {CURRENT: overall_summary(measure(current, SEEN))}
        check = overall_summary(measure(application, SEEN))
        if line(CURRENT, seen[CURRENT]) != line(CURRENT, check):
            raise SystemExit("STOP: ranking in memory does not match the application")

        print(f"===== questions already seen ({', '.join(SEEN)}) =====")
        print(header)
        print(line(CURRENT, seen[CURRENT]), flush=True)
        for name, instruction in CANDIDATE_MODELS.items():
            services[name] = in_memory(name, instruction)
            seen[name] = overall_summary(measure(services[name], SEEN))
            print(line(name, seen[name]), flush=True)

        base = seen[CURRENT]
        eligible = [
            name
            for name in CANDIDATE_MODELS
            if seen[name].recall > base.recall
            and seen[name].mrr >= base.mrr
            and seen[name].hit_rate >= base.hit_rate
        ]
        if not eligible:
            print("\nVERDICT: no model qualifies, the sealed questions are not measured.")
            return
        # max keeps the first of equal values, so a tie goes to the smaller model.
        chosen = max(eligible, key=lambda name: seen[name].recall)

        print(f"\n===== sealed questions, model {chosen} =====")
        reports = {name: measure(services[name], [SEALED]) for name in (CURRENT, chosen)}
        before, after = (overall_summary(reports[name]) for name in (CURRENT, chosen))
        print(header)
        print(line(CURRENT, before))
        print(line(chosen, after))
        print(f"\n{format_report(reports[chosen])}")
        adopted = (
            after.recall - before.recall >= 0.05 - 1e-9
            and after.mrr >= before.mrr
            and after.hit_rate >= before.hit_rate
        )
        print(f"\nVERDICT: {chosen} is {'ADOPTED' if adopted else 'NOT adopted'} by the rule.")


if __name__ == "__main__":
    main()
