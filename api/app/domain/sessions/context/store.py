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

"""上下文分层句柄登记处(E4 Inline & Spill): 超长工具结果移出窗口后的显式召回入口

设计思路(对齐演进方案E4, 叠加在既有ToolResultArchiver落盘管线之上):
1.既有归档链已解决"原文落盘+路径引用",但引用只有路径——LLM不知道归档内容
  是什么、何时需要读回;且引用随工具消息进入压缩管线后可能丢失;
2.本模块为会话级句柄登记处: 每次归档登记"句柄→(工具名/归档路径/规则摘要/规模)",
  句柄注入消息引用(Inline侧), 摘要帮助LLM判定是否需要recall读回全文(Spill侧);
3.摘要采用纯规则采样(首/中/末行+规模统计)而非LLM生成: 确定性、零成本、零延迟,
  摘要语义只需"辨识是什么"而非"理解内容",规则足够;
4.多副本边界: 句柄记录可经 ISessionSpillRegistry 写穿 Redis(跨副本召回兜底),
  Redis不可用时降级为进程内登记(仅本副本可召回,归档路径仍在消息中可read_file直读);
5.降级安全: 登记失败/超上限均不影响归档主链路(引用退化为纯路径格式)。
"""
import logging
from dataclasses import asdict, dataclass, fields
from typing import Dict, List, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from app.domain.ports.storage.context_spill_registry import ISessionSpillRegistry

logger = logging.getLogger(__name__)

# 句柄登记上限: 超出后FIFO淘汰最旧记录(会话内归档量级远低于此,
# 上限仅为防御长会话+高频归档的内存兜底)
_MAX_SPILL_RECORDS = 50

# 摘要采样行数(首/末各取一行, 中位一行): 三点采样足以辨识内容形态
_SUMMARY_SAMPLE_CHARS = 160

# 链式召回最大回溯深度(防异常链表成环/超长链导致无限回溯)
_MAX_CHAIN_DEPTH = 20


@dataclass
class SpillRecord:
    """单条溢出登记: 句柄到归档原文的显式映射

    Thread链式召回(E4): thread_id + source_step_id + source_event_id 记录
    来源上下文, parent_handle 指向同一Thread上一条句柄, 支持沿链找回
    "某一步骤/事件产生的结果及其前后文"; 字段均随记录写穿Redis, 跨副本一致。
    """
    handle: str            # 句柄(如 spill-0003-shell_execute)
    tool_name: str         # 来源工具名
    archive_path: str      # 沙箱归档文件路径(原文全文)
    summary: str           # 规则摘要(规模+三点采样,LLM判定是否读回的依据)
    chars: int             # 原文字符规模
    seq: int               # 会话内递增序号(与归档文件名序号一致)
    thread_id: str = ""          # 链所属Thread(会话维度,跨轮/跨步骤不变)
    source_step_id: str = ""     # 来源步骤id(计划步骤)
    source_event_id: str = ""    # 来源事件id(工具调用id)
    parent_handle: str = ""      # 同Thread上一条句柄(沿链回溯)


def _record_from_payload(payload: dict) -> Optional[SpillRecord]:
    """从共享登记payload还原记录(忽略未知字段,兼容旧版本缺省字段)"""
    if not isinstance(payload, dict):
        return None
    known = {field.name for field in fields(SpillRecord)}
    data = {key: value for key, value in payload.items() if key in known}
    try:
        return SpillRecord(**data)
    except TypeError:
        return None


def summarize_spill_text(raw_text: str, tool_name: str) -> str:
    """生成溢出结果的规则摘要(纯函数,无LLM/无状态)

    摘要结构: 规模 + 首行/中位行/末行采样(各截断至采样宽度),
    目标是让LLM"认出这是什么"而非复述内容。

    Args:
        raw_text: 工具结果完整序列化文本
        tool_name: 来源工具名(摘要前缀,辅助辨识)

    Returns:
        摘要字符串(单行,可直接嵌入引用)
    """
    chars = len(raw_text)
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if not lines:
        return f"{tool_name} 空结果({chars}字符)"
    first = lines[0][:_SUMMARY_SAMPLE_CHARS]
    mid = lines[len(lines) // 2][:_SUMMARY_SAMPLE_CHARS]
    last = lines[-1][:_SUMMARY_SAMPLE_CHARS]
    return f"{tool_name} {chars}字符/{len(lines)}行 | 首:{first} | 中:{mid} | 末:{last}"


class ContextStore:
    """会话级上下文分层登记处(Inline & Spill的Spill侧句柄注册表)

    实例生命周期与Agent任务一致(会话级,对齐ToolResultArchiver模式)。
    未注入共享登记时仅进程内有效(单副本部署/测试场景);注入
    ISessionSpillRegistry 后句柄写穿Redis,会话落到其它副本仍可按句柄召回。
    """

    def __init__(
        self,
        session_id: str = "",
        spill_registry: Optional["ISessionSpillRegistry"] = None,
    ) -> None:
        """构造函数,完成登记处初始化

        Args:
            session_id: 会话id(日志观测与Redis共享键维度)
            spill_registry: 跨副本共享登记(None=仅进程内,行为与改造前一致)
        """
        self._session_id = session_id
        self._spill_registry = spill_registry
        self._records: Dict[str, SpillRecord] = {}
        self._seq = 0
        self._last_handle = ""  # Thread链尾(新记录parent_handle指向它)

    def register(
            self, tool_name: str, archive_path: str, summary: Optional[str] = None,
            step_id: str = "", event_id: str = "",
    ) -> str:
        """登记一条溢出记录并返回句柄

        超上限时FIFO淘汰最旧记录(其归档文件仍在沙箱,LLM仍可经路径直读,
        仅失去句柄召回语义),登记异常不抛出(调用方降级纯路径引用)。

        Args:
            tool_name: 来源工具名
            archive_path: 归档文件路径(沙箱内)
            summary: 预生成摘要(None时内部生成)
            step_id: 来源步骤id(Thread链溯源)
            event_id: 来源事件id(工具调用id)

        Returns:
            句柄(如 spill-0003-shell_execute)
        """
        return self._add_record(
            tool_name, archive_path, summary or "", 0, None,
            step_id=step_id, event_id=event_id,
        )

    def register_with_text(
            self, tool_name: str, archive_path: str, raw_text: str,
            step_id: str = "", event_id: str = "",
    ) -> str:
        """登记并同步生成规则摘要与规模统计(进程内入口,不写穿Redis)

        Args:
            tool_name: 来源工具名
            archive_path: 归档文件路径(沙箱内)
            raw_text: 归档原文(摘要与chars统计依据,不存储原文本身)
            step_id: 来源步骤id(Thread链溯源)
            event_id: 来源事件id(工具调用id)

        Returns:
            句柄(如 spill-0003-shell_execute)
        """
        return self._add_record(
            tool_name, archive_path, summarize_spill_text(raw_text, tool_name), len(raw_text), None,
            step_id=step_id, event_id=event_id,
        )

    async def register_spill(
        self, tool_name: str, archive_path: str, raw_text: str,
        step_id: str = "", event_id: str = "",
    ) -> str:
        """生产入口: 登记句柄并写穿共享登记(跨副本召回)

        序号优先由 Redis 会话维度INCR分配(多副本不重号);Redis不可用时退回
        进程内自增并降级为"仅本副本可召回",归档路径仍在消息引用中可直读。
        Thread链字段(parent_handle/step/event)随记录一同写穿,跨副本沿链召回语义一致。

        Returns:
            句柄(如 spill-0003-shell_execute)
        """
        summary = summarize_spill_text(raw_text, tool_name)
        seq: Optional[int] = None
        if self._spill_registry is not None and self._session_id:
            try:
                seq = await self._spill_registry.allocate_seq(self._session_id)
            except Exception as e:  # 共享序号不可用: 降级进程内,不阻断归档
                logger.debug(f"Shared handle sequence allocation error (degraded to in-process): {e}")
        handle = self._add_record(
            tool_name, archive_path, summary, len(raw_text), seq,
            step_id=step_id, event_id=event_id,
        )
        if self._spill_registry is not None and self._session_id:
            try:
                await self._spill_registry.save(self._session_id, asdict(self._records[handle]))
            except Exception as e:  # 写穿失败: 保留本副本登记,仅跨副本召回不可用
                logger.debug(f"Handle write-through shared registration error (degraded to local replica): handle={handle}, err={e}")
        return handle

    def _add_record(
        self,
        tool_name: str,
        archive_path: str,
        summary: str,
        chars: int,
        seq: Optional[int],
        step_id: str = "",
        event_id: str = "",
    ) -> str:
        """写入本地登记并返回句柄(seq=None时用进程内自增;顺带串接Thread链)"""
        if seq is None:
            self._seq += 1
            seq = self._seq
        else:
            self._seq = max(self._seq, seq)
        safe_name = tool_name[:32] or "tool"
        handle = f"spill-{seq:04d}-{safe_name}"
        self._records[handle] = SpillRecord(
            handle=handle,
            tool_name=tool_name,
            archive_path=archive_path,
            summary=summary,
            chars=chars,
            seq=seq,
            thread_id=self._session_id,
            source_step_id=step_id,
            source_event_id=event_id,
            parent_handle=self._last_handle,
        )
        self._last_handle = handle
        self._evict_if_needed()
        return handle

    def _remember(self, record: SpillRecord) -> None:
        """回源命中后写入本地镜像(重复召回走内存,减少Redis往返)"""
        if record.handle in self._records:
            return
        self._records[record.handle] = record
        self._seq = max(self._seq, record.seq)
        self._evict_if_needed()

    def _evict_if_needed(self) -> None:
        """超上限FIFO淘汰最旧记录(归档文件仍在沙箱,可经路径直读)"""
        if len(self._records) <= _MAX_SPILL_RECORDS:
            return
        oldest = next(iter(self._records))
        self._records.pop(oldest)
        logger.debug(
            f"Context handle registrations exceeded limit, evicted oldest record: session={self._session_id}, handle={oldest}"
        )

    def get(self, handle: str) -> Optional[SpillRecord]:
        """按句柄查询单条记录(仅本副本内存,未命中返回None)

        Args:
            handle: 句柄
        """
        return self._records.get(handle)

    async def get_record(self, handle: str) -> Optional[SpillRecord]:
        """按句柄查询(本地优先,未命中回源共享登记;存储异常降级None)

        Args:
            handle: 句柄
        """
        local = self._records.get(handle)
        if local is not None or self._spill_registry is None or not self._session_id:
            return local
        try:
            payload = await self._spill_registry.fetch(self._session_id, handle)
        except Exception as e:  # 存储不可用: 降级本地未命中,不抛出中断任务
            logger.debug(f"Handle origin lookup error (degraded, miss): handle={handle}, err={e}")
            return None
        record = _record_from_payload(payload)
        if record is None:
            return None
        self._remember(record)
        return record

    def list_records(self) -> List[SpillRecord]:
        """列出本副本登记记录(登记序,recall工具未知句柄时自描述引导用)"""
        return list(self._records.values())

    async def list_records_shared(self) -> List[SpillRecord]:
        """列出会话共享登记并与本副本合并(按序号升序,跨副本清单完整)

        共享登记不可用时降级返回本副本记录(不抛出,recall仍可用)。
        """
        local = list(self._records.values())
        if self._spill_registry is None or not self._session_id:
            return local
        try:
            payloads = await self._spill_registry.list_records(self._session_id)
        except Exception as e:
            logger.debug(f"Shared handle list query error (degraded to local replica): err={e}")
            return local
        merged: Dict[str, SpillRecord] = {}
        for payload in payloads:
            record = _record_from_payload(payload)
            if record is None:
                continue
            merged[record.handle] = record
            self._remember(record)
        for record in local:
            merged.setdefault(record.handle, record)
        return sorted(merged.values(), key=lambda item: item.seq)

    async def get_chain(self, handle: str, max_depth: int = _MAX_CHAIN_DEPTH) -> Tuple[List[SpillRecord], bool]:
        """沿Thread链回溯句柄(从最早到当前),跨副本经共享登记回源

        Args:
            handle: 链尾句柄(通常为本次recall的目标)
            max_depth: 最大回溯深度(防环/超长链)

        Returns:
            (records, broken): records按seq升序(最早→当前);
            broken=True表示链在中间断裂(父句柄失效/被淘汰/存储不可用),
            此时返回已成功回溯到的连续片段,调用方可提示"链不完整"
        """
        chain: List[SpillRecord] = []
        visited: set = set()
        current = handle
        broken = False
        while current:
            if current in visited or len(chain) >= max_depth:
                broken = True
                break
            visited.add(current)
            record = await self.get_record(current)
            if record is None:
                broken = True
                break
            chain.append(record)
            current = record.parent_handle
        chain.reverse()
        return chain, broken

    def __len__(self) -> int:
        """当前登记条数(测试与观测用)"""
        return len(self._records)