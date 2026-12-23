from typing import Literal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from copilot import main
from copilot.core.config import Settings

DOC_PATHS = ["/docs", "/redoc", "/openapi.json"]


def build_app(
    monkeypatch: pytest.MonkeyPatch, environment: Literal["dev", "test", "prod"]
) -> FastAPI:
    settings = Settings(_env_file=None, environment=environment)
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    return main.create_app()


@pytest.mark.parametrize("path", DOC_PATHS)
def test_the_documentation_is_not_published_in_production(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    client = TestClient(build_app(monkeypatch, "prod"))
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", DOC_PATHS)
def test_the_documentation_is_published_in_development(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    client = TestClient(build_app(monkeypatch, "dev"))
    assert client.get(path).status_code == 200


def test_the_api_itself_still_answers_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(build_app(monkeypatch, "prod"))
    assert client.get("/api/v1/health").status_code == 200
