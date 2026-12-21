from pathlib import Path

from copilot.evaluation.dataset import CATEGORIES, load_questions

QUESTIONS = Path(__file__).resolve().parents[2] / "data" / "eval" / "questions.yaml"


def test_the_evaluation_set_is_large_enough_and_covers_every_category() -> None:
    questions = load_questions(QUESTIONS)
    assert len(questions) >= 40
    assert {question.category for question in questions} == set(CATEGORIES)


def test_a_question_does_not_expect_the_same_chunk_twice() -> None:
    for question in load_questions(QUESTIONS):
        assert len(set(question.expected)) == len(question.expected), question.id
