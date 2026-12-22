from copilot.providers.rerankers import DEFAULT_RERANK_MODEL, FakeReranker, FastEmbedReranker

QUESTION = "how do I roll back a deploy"
ROLLBACK = "If the errors started with the deploy, roll back with kubectl rollout undo."
CACHE = "Purge the pricing cache once per hour."


def test_there_is_one_score_per_passage_in_the_same_order() -> None:
    scores = FakeReranker().score(QUESTION, [CACHE, ROLLBACK, CACHE])
    assert len(scores) == 3
    assert scores[0] == scores[2]
    assert scores[1] > scores[0]


def test_the_passage_sharing_more_words_scores_higher() -> None:
    cache, rollback = FakeReranker().score(QUESTION, [CACHE, ROLLBACK])
    assert rollback > cache


def test_case_and_punctuation_are_ignored() -> None:
    reranker = FakeReranker()
    assert reranker.score("Roll BACK!", ["roll back."]) == reranker.score(
        "roll back", ["ROLL, BACK"]
    )


def test_no_passage_gives_no_score() -> None:
    assert FakeReranker().score(QUESTION, []) == []


def test_an_empty_question_gives_zero_scores() -> None:
    assert FakeReranker().score("", [ROLLBACK, CACHE]) == [0.0, 0.0]


def test_the_real_reranker_loads_nothing_until_it_is_used() -> None:
    reranker = FastEmbedReranker()
    assert reranker.name == DEFAULT_RERANK_MODEL
    assert reranker.score(QUESTION, []) == []
