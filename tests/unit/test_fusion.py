import pytest

from copilot.rag.fusion import reciprocal_rank_fusion


def test_a_chunk_found_by_both_searches_beats_a_chunk_found_by_one() -> None:
    fused = reciprocal_rank_fusion([[1, 2, 3], [3, 4]])
    assert [chunk_id for chunk_id, _ in fused] == [3, 1, 2, 4]


def test_the_score_follows_the_formula() -> None:
    scores = dict(reciprocal_rank_fusion([[1, 2, 3], [3, 4]]))
    assert scores[3] == pytest.approx(1 / 63 + 1 / 61)
    assert scores[1] == pytest.approx(1 / 61)


def test_a_single_ranking_keeps_its_order() -> None:
    fused = reciprocal_rank_fusion([[7, 5, 9]])
    assert [chunk_id for chunk_id, _ in fused] == [7, 5, 9]


def test_nothing_to_fuse_gives_nothing() -> None:
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []


def test_ties_are_broken_by_id() -> None:
    fused = reciprocal_rank_fusion([[5], [2]])
    assert [chunk_id for chunk_id, _ in fused] == [2, 5]
