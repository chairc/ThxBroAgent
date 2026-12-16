# -*- coding: utf-8 -*-
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""知识库计入资料库配额的单元测试。"""
from typing import Optional

import pytest

from app.application.knowledge.service import KnowledgeService
from app.domain.knowledge.models.knowledge import KnowledgeBase, KnowledgeDocument


class _FakeKnowledgeRepository:
    """知识库仓储替身"""

    def __init__(self) -> None:
        self.kb = KnowledgeBase(user_id="u1", name="kb")
        self.doc = KnowledgeDocument(
            kb_id=self.kb.id, filename="a.txt", content="hello", char_count=5,
        )
        self.deleted_documents = []
        self.deleted_bases = []
        self.kb_bytes = 5

    async def get_knowledge_base_by_id(self, kb_id: str):
        return self.kb if kb_id == self.kb.id else None

    async def get_document_by_id(self, doc_id: str):
        return self.doc if doc_id == self.doc.id else None

    async def delete_document(self, doc_id: str) -> None:
        self.deleted_documents.append(doc_id)

    async def sum_kb_document_bytes(self, kb_id: str) -> int:
        return self.kb_bytes

    async def delete_knowledge_base(self, kb_id: str) -> None:
        self.deleted_bases.append(kb_id)

    async def save_document(self, doc) -> None:
        return None

    async def save_chunks(self, chunks) -> None:
        return None


class _FakeUow:
    """UoW 替身"""

    def __init__(self, repo: _FakeKnowledgeRepository) -> None:
        self.knowledge = repo

    async def __aenter__(self) -> "_FakeUow":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        return False


class _FakeQuotaService:
    """配额服务替身"""

    def __init__(self) -> None:
        self.calls = []

    async def ensure_capacity(self, user_id: str, delta_bytes: int) -> None:
        self.calls.append(("ensure", user_id, delta_bytes))

    async def add_usage(self, user_id: str, delta_bytes: int) -> None:
        self.calls.append(("add", user_id, delta_bytes))


def _service(repo: _FakeKnowledgeRepository, quota: Optional[_FakeQuotaService]):
    return KnowledgeService(
        uow_factory=lambda: _FakeUow(repo),
        quota_service=quota,
    )


@pytest.mark.asyncio
async def test_delete_document_subtracts_bytes():
    repo = _FakeKnowledgeRepository()
    quota = _FakeQuotaService()

    await _service(repo, quota).delete_document("u1", repo.kb.id, repo.doc.id)

    assert repo.deleted_documents == [repo.doc.id]
    assert quota.calls == [("add", "u1", -5)]


@pytest.mark.asyncio
async def test_delete_knowledge_base_subtracts_bytes():
    repo = _FakeKnowledgeRepository()
    quota = _FakeQuotaService()

    await _service(repo, quota).delete_knowledge_base("u1", repo.kb.id)

    assert repo.deleted_bases == [repo.kb.id]
    assert quota.calls == [("add", "u1", -5)]


@pytest.mark.asyncio
async def test_add_document_checks_and_adds_quota(monkeypatch):
    repo = _FakeKnowledgeRepository()
    quota = _FakeQuotaService()
    service = _service(repo, quota)
    monkeypatch.setattr(
        service, "_build_pieces", lambda kb, content: [("hello", None)],
    )

    async def _no_index_assets(kb, pieces):
        return None, None

    monkeypatch.setattr(service, "_build_index_assets", _no_index_assets)

    doc = await service.add_document("u1", repo.kb.id, "a.txt", "hello")

    assert doc.char_count == 5
    assert quota.calls == [("ensure", "u1", 5), ("add", "u1", 5)]
