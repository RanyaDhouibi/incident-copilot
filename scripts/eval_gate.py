"""E16, before merging: does the abstention gate still hold with the new embedding model?

The gate reads the reranker scores of the 20 chunks that the search returns, so a new embedding
model can change it. No language model is called.
"""

from pathlib import Path

from sqlalchemy.orm import Session

from copilot.db.session import get_engine
from copilot.evaluation.dataset import load_questions
from copilot.evaluation.report import overall_summary
from copilot.evaluation.runner import run_evaluation
from copilot.providers.factory import get_embedding_provider, get_reranker
from copilot.providers.llm import MockLLM
from copilot.services.answering import AnswerService
from copilot.services.search import SearchService

# The questions on which the gate was measured with the previous model (E7): 4 of 6
# unanswerable ones refused, 3 of 63 answerable ones refused.
GATE_SETS = ["questions.yaml", "sealed-e6.yaml"]
SEARCH_SETS = [
    "questions.yaml",
    "sealed-e6.yaml",
    "sealed-e14.yaml",
    "sealed-e15.yaml",
    "sealed-e16.yaml",
]


def main():
    with Session(get_engine()) as session:
        provider = get_embedding_provider()
        search = SearchService(session, provider, get_reranker())
        print(f"model: {provider.name}")

        print("\n===== search with the application (codes, k=5) =====")
        print(f"{'questions':<18}{'n':>4}{'recall':>8}{'mrr':>7}{'hit':>7}")
        for name in SEARCH_SETS:
            questions = load_questions(Path("data/eval") / name)
            found = overall_summary(run_evaluation(search.search, questions, 5))
            print(
                f"{name:<18}{found.questions:>4}{found.recall:>8.2f}"
                f"{found.mrr:>7.2f}{found.hit_rate:>7.2f}"
            )

        answers = AnswerService(search, MockLLM())
        unanswerable, refused_rightly, answerable, refused_wrongly = 0, [], 0, []
        for name in GATE_SETS:
            for question in load_questions(Path("data/eval") / name):
                refused = answers.answer(question.question).reason == "weak_evidence"
                if question.answerable:
                    answerable += 1
                    refused_wrongly += [question.id] if refused else []
                else:
                    unanswerable += 1
                    refused_rightly += [question.id] if refused else []

        print("\n===== abstention gate =====")
        print(f"unanswerable refused: {len(refused_rightly)} of {unanswerable} {refused_rightly}")
        print(f"answerable refused:   {len(refused_wrongly)} of {answerable} {refused_wrongly}")
        passed = len(refused_rightly) >= 4 and len(refused_wrongly) <= 3
        print(f"\nVERDICT: the gate {'HOLDS' if passed else 'does NOT hold'}.")


if __name__ == "__main__":
    main()
