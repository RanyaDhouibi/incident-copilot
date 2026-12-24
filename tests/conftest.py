import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from copilot.main import create_app

# The tests never call a real model, whatever .env says.
os.environ["LLM_PROVIDER"] = "mock"


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:  # le `with` déclenche le lifespan
        yield test_client
