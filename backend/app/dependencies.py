from __future__ import annotations

from functools import lru_cache

from backend.app.services.repository import KnowledgeRepository


@lru_cache
def get_repository() -> KnowledgeRepository:
    return KnowledgeRepository()
