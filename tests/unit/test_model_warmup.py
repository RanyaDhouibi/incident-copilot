import asyncio

import pytest
from fastapi import FastAPI

from copilot import main
from copilot.core.config import Settings
from copilot.providers import warmup
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.providers.rerankers import FakeReranker


def test_warm_up_loads_both_models_and_reports_each(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(warmup, "get_embedding_provider", lambda: FakeEmbeddingProvider())
    monkeypatch.setattr(warmup, "get_reranker", lambda: FakeReranker())

    timings = warmup.warm_up()

    assert [name for name, _ in timings] == ["fake-hash-384", "fake-overlap"]
    assert all(seconds >= 0 for _, seconds in timings)


def run_startup(monkeypatch: pytest.MonkeyPatch, preload: bool) -> list[str]:
    calls: list[str] = []

    def fake_warm_up() -> list[tuple[str, float]]:
        calls.append("warm_up")
        return []

    settings = Settings(_env_file=None, preload_models=preload)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "setup_logging", lambda level: None)
    monkeypatch.setattr(main, "dispose_engine", lambda: None)
    monkeypatch.setattr(main, "warm_up", fake_warm_up)

    async def start_and_stop() -> None:
        async with main.lifespan(FastAPI()):
            pass

    asyncio.run(start_and_stop())
    return calls


def test_the_models_are_loaded_at_startup_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_startup(monkeypatch, preload=True) == ["warm_up"]


def test_the_models_are_not_loaded_at_startup_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_startup(monkeypatch, preload=False) == []
