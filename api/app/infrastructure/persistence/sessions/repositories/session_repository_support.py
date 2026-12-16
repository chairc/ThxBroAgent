#!/usr/bin/env python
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

"""会话仓储 DB 实现。

实现会话与事件的分页查询、状态更新与并发安全写入。
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from pydantic import TypeAdapter
from sqlalchemy import func

from app.domain.sessions.models.event import Event
from app.core.timeutil import utc_now
from app.domain.knowledge.text.cjk_tokenizer import join_tokens, tokenize

logger = logging.getLogger(__name__)

# 同路径文件历史版本保留上限(upsert_file): 防长会话反复改写同一文件
# 导致session.files JSONB无限膨胀;超出按追加顺序(时间序)淘汰最旧版本
_MAX_FILE_VERSIONS_PER_PATH = 3

_EVENT_INDEX_TEXT_MAX_CHARS = 8000

_TOOL_RESULT_DATA_PERSIST_LIMIT = 32 * 1024

_EVENT_ADAPTER = TypeAdapter(Event)

def _slim_tool_result_payload(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """工具事件function_result.data超限瘦身(持久化边界, 纯函数)

    data序列化超上限时以{"_persist_truncated": true, "_original_chars": N}
    存根替换; 其余字段(message/success/code)原样保留。解析异常fail-open原样返回。
    """
    result = event_data.get("function_result")
    if not isinstance(result, dict) or result.get("data") is None:
        return event_data
    try:
        size = len(json.dumps(result["data"], ensure_ascii=False))
    except (TypeError, ValueError):
        return event_data
    if size <= _TOOL_RESULT_DATA_PERSIST_LIMIT:
        return event_data
    result["data"] = {"_persist_truncated": True, "_original_chars": size}
    return event_data

def _parse_event_created_at(raw: Any) -> Optional[datetime]:
    """解析事件created_at为datetime(S2分叉行表复制用,失败回退当前时间)"""
    if isinstance(raw, datetime):
        return raw
    try:
        return datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        # 回退值同基准: UTC naive(不能用本地 datetime.now(), 详见 core.timeutil)
        return utc_now()

def _utc_cutoff(older_than_seconds: int, now: Optional[datetime] = None) -> datetime:
    """时间阈值纯函数: UTC naive 的 "now - older_than_seconds"

    必须与列内 naive UTC 同基准。历史缺陷: 用本地 `datetime.now()`(东八区)
    与 DB 的 UTC `created_at` 比较, 阈值整体前移 8 小时, 时间保护窗口失效
    (刚创建的空会话满足 `created_at < threshold` 而被误删)。

    Args:
        older_than_seconds: 阈值窗口秒数
        now: 基准时间(仅测试注入用, 生产走 utc_now())
    """
    base = now if now is not None else utc_now()
    return base - timedelta(seconds=older_than_seconds)

def _build_event_search_vector(event_data: Dict[str, Any]):
    """为消息类事件构建FTS向量表达式(非索引目标返回None)

    与knowledge_chunks同款链路: CJK bigram预分词 → to_tsvector('simple')。
    索引范围(生产实勘修正):
    - user消息全量入索引(用户输入均为真实检索目标);
    - assistant仅"最终回复"(is_final=true且is_thinking≠true)入索引——
      ReAct中间轮英文思考(is_thinking=true,占assistant消息93%)与
      轮间状态行(is_final=false)均为过程噪音,入索引致同一回复多版本
      重复命中并稀释召回质量(实测"盘点"5条命中3条为过程内容);
    - 工具/心跳/计划等无role事件不入索引。
    """
    role = event_data.get("role")
    message = event_data.get("message")
    if role not in ("user", "assistant") or not isinstance(message, str) or not message.strip():
        return None
    if role == "assistant" and not (
            event_data.get("is_final") is True and event_data.get("is_thinking") is not True
    ):
        return None
    tokens = join_tokens(tokenize(message[:_EVENT_INDEX_TEXT_MAX_CHARS]), separator=" ")
    return func.to_tsvector("simple", tokens)

def _merge_file_versions(existing_files: List[Dict[str, Any]], file_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """upsert_file核心合并逻辑(纯函数,便于单测): 同路径分类+版本限量

    - 中间态/失败态(非SYNCED)旧记录: 移除(状态机推进,防残留)
    - SYNCED旧记录: 保留(跨轮同名交付物版本共存,生产85d3d265根因:
      旧语义无差别删除导致第二轮同名交付覆盖第一轮附件)
    - 同id记录: 移除后由新记录等效原位更新(状态改写场景)
    - 幂等去重: 新SYNCED记录与最新历史版本内容指纹一致(key+size相同)时
      不追加——防同轮多通道(file工具同步/步骤附件声明/增量扫描)对同一
      未变文件重复登记(E2E实测brief_q3.md×3);跨轮内容变化时key必变,
      版本共存语义不受影响
    - SYNCED版本数超上限: 按追加顺序淘汰最旧(追加序即时间序)
    """
    filepath = file_data.get("filepath", "")
    same_path = [f for f in existing_files if f.get("filepath", "") == filepath]
    kept_versions = [
        f for f in same_path
        if f.get("sync_status") == "SYNCED" and f.get("id") != file_data.get("id")
    ]
    # 幂等去重: 全新id的重复同步且内容未变时直接复用既有版本(含中间态清理);
    # 同id原位更新(状态改写)不走去重——需drop旧id后追加新记录,防文件丢失
    same_id_exists = any(f.get("id") == file_data.get("id") for f in same_path)
    if (
        not same_id_exists
        and file_data.get("sync_status") == "SYNCED"
        and kept_versions
        and kept_versions[-1].get("key")
        and kept_versions[-1].get("key") == file_data.get("key")
        and kept_versions[-1].get("size") == file_data.get("size")
    ):
        drop_ids = {f.get("id") for f in same_path} - {f.get("id") for f in kept_versions}
        return [f for f in existing_files if f.get("id") not in drop_ids]
    if len(kept_versions) >= _MAX_FILE_VERSIONS_PER_PATH:
        drop_count = len(kept_versions) - _MAX_FILE_VERSIONS_PER_PATH + 1
        keep_ids = {f.get("id") for f in kept_versions[drop_count:]}
        kept_versions = [f for f in kept_versions if f.get("id") in keep_ids]
    drop_ids = {f.get("id") for f in same_path} - {f.get("id") for f in kept_versions}
    new_files = [f for f in existing_files if f.get("id") not in drop_ids]
    new_files.append(file_data)
    return new_files

