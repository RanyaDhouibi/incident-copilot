import pytest

from copilot.rag.diversity import cap_per_document


def test_a_cap_of_one_keeps_the_first_item_of_each_document() -> None:
    items = ["a1", "a2", "b1", "a3", "c1"]
    assert cap_per_document(items, lambda item: item[0], 1) == ["a1", "b1", "c1"]


def test_a_cap_of_two_keeps_the_order_and_drops_the_third() -> None:
    items = ["a1", "a2", "b1", "a3", "b2"]
    assert cap_per_document(items, lambda item: item[0], 2) == ["a1", "a2", "b1", "b2"]


def test_a_large_cap_changes_nothing() -> None:
    items = ["a1", "a2", "b1"]
    assert cap_per_document(items, lambda item: item[0], 10) == items


def test_an_empty_list_stays_empty() -> None:
    assert cap_per_document([], lambda item: item, 1) == []


def test_a_cap_below_one_is_refused() -> None:
    with pytest.raises(ValueError):
        cap_per_document(["a1"], lambda item: item[0], 0)
