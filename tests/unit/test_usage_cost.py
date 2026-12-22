import pytest

from copilot.services.usage import estimate_cost


def test_one_million_tokens_each_way() -> None:
    assert estimate_cost(1_000_000, 1_000_000, 3.0, 15.0) == 18.0


def test_a_small_usage() -> None:
    assert estimate_cost(1000, 500, 3.0, 15.0) == pytest.approx(0.0105)


def test_no_tokens_cost_nothing() -> None:
    assert estimate_cost(0, 0, 3.0, 15.0) == 0.0


def test_a_free_model_costs_nothing() -> None:
    assert estimate_cost(5000, 900, 0.0, 0.0) == 0.0
