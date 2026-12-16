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

"""验证知识块内容、索引和宽召回保持一致"""

from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.dialects import postgresql

from app.application.knowledge.service import KnowledgeService
from app.domain.knowledge.models.knowledge import KnowledgeBase, KnowledgeChunk, KnowledgeSearchHit
from app.infrastructure.persistence.knowledge.repositories.db_knowledge_repository import DBKnowledgeRepository


@pytest.mark.asyncio
async def test_vector_query_binds_numeric_array_and_checks_norm() -> None:
    db = AsyncMock()
    db.execute.return_value = Mock()
    db.execute.return_value.all.return_value = []
    repo = DBKnowledgeRepository(db)
    for vector in ("[]", "[0,0]", "[null]", "[1,NaN]", "[1]"):
        await repo.search_chunks(["kb"], "__VECTOR__:" + vector, 3)
    db.execute.assert_awaited_once()
    stmt = db.execute.await_args.args[0].compile(dialect=postgresql.dialect())
    assert [1.0] in stmt.params.values()
    sql = str(stmt).lower()
    assert "array{" not in sql and "nullif" in sql and "cardinality" in sql


def _service(method: str) -> tuple[KnowledgeService, AsyncMock, AsyncMock]:
    uow = AsyncMock()
    uow.__aenter__.return_value = uow
    embed = AsyncMock()
    embed.embed_batch.return_value = [[0.2, 0.8]]
    kb = KnowledgeBase(id="kb", user_id="u", name="kb", index_method=method, retrieval_mode="fulltext")
    service = KnowledgeService(Mock(return_value=uow), embed)
    service._get_owned_kb = AsyncMock(return_value=kb)
    service._get_owned_document = AsyncMock()
    uow.knowledge.list_knowledge_bases_by_user.return_value = [kb]
    return service, uow.knowledge, embed


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["economy", "high_quality"])
async def test_updated_child_and_manual_add_use_ingestion_index(method: str) -> None:
    service, repo, embed = _service(method)
    child = KnowledgeChunk(
        document_id="doc", kb_id="kb", content="oldprice", keywords=["oldprice"],
        parent_content="cost oldprice USD",
    )
    service._get_owned_chunk = AsyncMock(return_value=child)
    await service.update_chunk("u", "kb", child.id, "newprice")
    repo.max_chunk_seq.return_value = 1
    repo.count_chunks_by_document.return_value = 2
    await service.add_chunk("u", "kb", "doc", "newprice")
    assert child.parent_content == "cost newprice USD"
    repo.update_parent_snapshot.assert_awaited_once_with("doc", "cost oldprice USD", "cost newprice USD")
    for call in repo.save_chunk.await_args_list:
        chunk = call.args[0]
        if method == "economy":
            assert "newprice" in chunk.keywords and "oldprice" not in chunk.keywords
            embed.embed_batch.assert_not_called()
        else:
            assert chunk.embedding == [0.2, 0.8] and chunk.keywords is None
    if method != "economy":
        assert embed.embed_batch.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(("fetch", "count"), [(None, 3), (12, 12)])
async def test_rerank_receives_wide_candidates_only_when_requested(fetch: int | None, count: int) -> None:
    service, repo, _ = _service("economy")
    repo.search_chunks.return_value = [
        KnowledgeSearchHit(kb_id="kb", kb_name="kb", document_id="d", document_name="doc",
                           seq=i, content="price", rank=1 / (i + 1))
        for i in range(12)
    ]
    result = await service.search("u", "price", ["kb"], top_k=3, fetch_k=fetch)
    assert len(result.hits) == count
