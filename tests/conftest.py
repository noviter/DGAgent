from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.core.database import init_db
from backend.app.main import app
from backend.app.services.repository import KnowledgeRepository


@pytest.fixture(scope="session")
def repo() -> KnowledgeRepository:
    return KnowledgeRepository()


@pytest.fixture(scope="session")
def client() -> TestClient:
    init_db()
    with TestClient(app) as test_client:
        yield test_client
