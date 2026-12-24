"""E15: does adding the other half of a procedure improve the retrieval?

A runbook describes a symptom in two chunks, Diagnosis and Mitigation. Each variant takes the
results of the `codes` search and, for the first hits, puts the other half right after the one
that was found. k does not change, so the last results drop out. Only positions are scored;
nothing in the application is modified by this script.
"""

from dataclasses import replace
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, Document, DocumentVersion
from copilot.db.session import get_engine
from copilot.evaluation.dataset import load_questions
from copilot.evaluation.report import format_report, overall_summary
from copilot.evaluation.runner import run_evaluation
from copilot.providers.factory import get_embedding_provider
from copilot.services.search import SearchService

K = 5
# Name of the variant: how many of the first hits get their other half.
VARIANTS = {"codes": 0, "first": 1, "top2": 2, "all": K}
OTHER_HALF = {"Diagnosis": "Mitigation", "Mitigation": "Diagnosis"}


def complete(hits, known, depth):
    """Insert after each of the `depth` first hits the other half of its procedure."""
    result, seen = [], set()
    for position, hit in enumerate(hits):
        group = [hit]
        parent, _, name = hit.heading_path.rpartition(" > ")
        if position < depth and name in OTHER_HALF:
            other = f"{parent} > {OTHER_HALF[name]}"
            if (hit.source_path, other) in known:
                group.append(replace(hit, heading_path=other))
        for item in group:
            key = (item.source_path, item.heading_path)
            if key not in seen:
                seen.add(key)
                result.append(item)
    return result[:K]


def measure(service, known, path, depth):
    def search(text, limit):
        return complete(service.search(text, limit, mode="codes"), known, depth)

    return run_evaluation(search, load_questions(Path(path)), K)


def line(name, summary):
    return f"{name:<8}{summary.recall:>7.2f}{summary.mrr:>7.2f}{summary.hit_rate:>7.2f}"


def main():
    with Session(get_engine()) as session:
        rows = session.execute(
            select(Document.source_path, Chunk.heading_path)
            .join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .join(Chunk, Chunk.version_id == DocumentVersion.id)
            .where(DocumentVersion.is_current.is_(True))
        )
        known = {(source, heading) for source, heading in rows}
        service = SearchService(session, get_embedding_provider())

        header = f"{'variant':<8}{'recall':>7}{'mrr':>7}{'hit':>7}"
        print("===== development questions (questions.yaml) =====")
        print(header)
        dev = {}
        for name, depth in VARIANTS.items():
            report = measure(service, known, "data/eval/questions.yaml", depth)
            dev[name] = overall_summary(report)
            print(line(name, dev[name]))

        base = dev["codes"]
        eligible = [
            name
            for name in VARIANTS
            if dev[name].recall > base.recall
            and dev[name].mrr >= base.mrr
            and dev[name].hit_rate >= base.hit_rate
        ]
        if not eligible:
            print("\nVERDICT: no variant qualifies, the sealed questions are not measured.")
            return
        # max keeps the first of equal values, so a tie goes to the variant that adds less.
        chosen = max(eligible, key=lambda name: dev[name].recall)

        print(f"\n===== sealed questions, variant '{chosen}' =====")
        reports = {
            name: measure(service, known, "data/eval/sealed-e15.yaml", VARIANTS[name])
            for name in ("codes", chosen)
        }
        before, after = (overall_summary(reports[name]) for name in ("codes", chosen))
        print(header)
        print(line("codes", before))
        print(line(chosen, after))
        print(f"\n{format_report(reports[chosen])}")
        adopted = (
            after.recall - before.recall >= 0.05 - 1e-9
            and after.mrr >= before.mrr
            and after.hit_rate >= before.hit_rate
        )
        print(f"\nVERDICT: '{chosen}' is {'ADOPTED' if adopted else 'NOT adopted'} by the rule.")


if __name__ == "__main__":
    main()
