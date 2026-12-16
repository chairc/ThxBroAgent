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

"""超长工具结果外置归档器(truncate-and-store, 借鉴Hermes web_tools管道)

设计思路:
1.截断/预截断后原文不可恢复是会话内上下文治理的唯一缺口(浏览器翻页后快照过期、
  shell历史输出滚出,均无法重取);
2.超过归档阈值的原始结果先写入沙箱文件,再进入现有截断管线——消息保留归档路径引用,
  LLM需要完整内容时用现有read_file分页读取恢复(零新协议);
3.降级安全: 沙箱不可用/写入失败时跳过归档(等价现状纯截断),绝不影响工具主链路。
4.E4滞回防抖: 高水位进入溢出态后,低水位(高水位×ratio)以上的结果持续归档;
  进入后至少保持cooldown秒,期满且连续N次低于低水位才退出——避免结果在阈值
  附近上下波动时反复"归档-召回"抖动。
"""
import asyncio
import logging
import re
import time
from typing import Optional

from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.memory.models.memory_config import DEFAULT_MEMORY_CONFIG, MemoryConfig

logger = logging.getLogger(__name__)

# 归档文件名中的工具名清洗(仅保留安全字符,防路径注入)
_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9_\-]")

# 归档写入硬超时(秒): DockerSandbox共享client的read超时为660s,沙箱假死窗口下
# 无界等待会卡住工具热路径(审查Issue修复); 对齐项目轻量文件操作短超时先例
# (_FILE_HOTPATH_TIMEOUT_SECONDS=30),超时归入降级路径
_ARCHIVE_WRITE_TIMEOUT_SECONDS = 30


class _SpillState:
    """会话级溢出态(滞回状态机)"""

    __slots__ = ("active", "last_spill_at", "below_low_streak")

    def __init__(self) -> None:
        self.active = False          # 是否处于溢出态
        self.last_spill_at = 0.0     # 最近一次归档时间(monotonic秒)
        self.below_low_streak = 0    # 连续低于低水位次数(恢复条件)


class ToolResultArchiver:
    """超长工具结果沙箱归档器(会话级实例,序号保证文件名唯一)"""

    def __init__(
            self,
            sandbox: Sandbox,
            session_id: str = "",
            config: Optional[MemoryConfig] = None,
    ) -> None:
        """构造函数,完成归档器初始化

        Args:
            sandbox: 沙箱实例(协议: write_file)
            session_id: 会话id(仅日志观测用,文件名以序号保唯一)
            config: 记忆配置(None时用DEFAULT_MEMORY_CONFIG默认阈值)
        """
        self._sandbox = sandbox
        self._session_id = session_id
        self._config = config if config is not None else DEFAULT_MEMORY_CONFIG
        self._seq = 0  # 会话级递增序号(文件名唯一性依据)
        self._state = _SpillState()  # E4滞回状态(会话级,不跨会话串扰)

    def should_archive(self, raw_text: str) -> bool:
        """判断工具结果是否需要归档

        Args:
            raw_text: 工具原始输出

        Returns:
            bool: 需要归档返回 True
        """
        size = len(raw_text)
        high = max(1, int(self._config.oversized_archive_min_chars))
        ratio = min(1.0, max(0.5, float(self._config.spill_hysteresis_ratio)))
        low = max(1, int(high * ratio))
        recovery_checks = max(1, int(self._config.spill_recovery_checks))
        cooldown = max(0.0, float(self._config.spill_cooldown_seconds))
        now = time.monotonic()

        # 高水位: 进入/保持溢出态
        if size >= high:
            self._state.active = True
            self._state.last_spill_at = now
            self._state.below_low_streak = 0
            return True

        if not self._state.active:
            return False

        # 处于溢出态且达到低水位: 持续归档(与截断阈值对齐,不丢可恢复内容)
        if size >= low:
            self._state.last_spill_at = now
            self._state.below_low_streak = 0
            return True

        # 低于低水位: 冷却期内不退出(不重复触发状态切换)
        if now - self._state.last_spill_at < cooldown:
            self._state.below_low_streak = 0
            return False

        # 冷却期满: 连续恢复次数达标才退出溢出态
        self._state.below_low_streak += 1
        if self._state.below_low_streak >= recovery_checks:
            self._state.active = False
            self._state.below_low_streak = 0
            logger.debug(f"Session [{self._session_id}] overflow state recovered ({recovery_checks} consecutive checks below low watermark)")
        return False

    async def maybe_archive(
            self,
            raw_text: str,
            tool_name: str,
            dynamic_max_len: Optional[int] = None,
    ) -> Optional[str]:
        """按滞回阈值判定并将超长原始结果归档到沙箱文件

        Args:
            raw_text: 工具结果完整序列化文本
            tool_name: 工具名(归档文件命名与日志观测用)
            dynamic_max_len: 调用方基于剩余token预算计算的动态截断阈值(可选)
                提供且明确大于原文长度时(该结果不会被截断),跳过归档避免
                冗余归档与误导性恢复引用;None(未提供/计算失败)时保守归档。

        Returns:
            归档文件路径(未超阈值/不会截断/归档失败时返回None,调用方降级为纯截断)
        """
        # 1.滞回阈值判定: 未达触发条件零开销直接返回(等价现状)
        if not raw_text:
            return None
        if not self.should_archive(raw_text):
            return None

        # 2.截断对齐: 动态阈值明确大于原文(不会截断)时跳过归档(审查Issue修复)
        if dynamic_max_len is not None and len(raw_text) < dynamic_max_len:
            logger.debug(
                f"Oversized result skipped archiving (dynamic truncation threshold {dynamic_max_len} covers original {len(raw_text)} chars): "
                f"tool={tool_name}"
            )
            return None

        # 3.构建归档路径(序号递增+工具名清洗)
        self._seq += 1
        safe_name = _SAFE_NAME_RE.sub("_", tool_name)[:40] or "tool"
        filepath = f"{self._config.oversized_archive_dir}/archive-{self._seq:04d}-{safe_name}.txt"

        # 4.写入沙箱(硬超时兜底+失败降级None,不影响工具主链路)
        try:
            result = await asyncio.wait_for(
                self._sandbox.write_file(filepath=filepath, content=raw_text),
                timeout=_ARCHIVE_WRITE_TIMEOUT_SECONDS,
            )
            if not result.success:
                logger.warning(
                    f"Failed to archive oversized result (fallback to plain truncation): session={self._session_id}, "
                    f"tool={tool_name}, chars={len(raw_text)}, err={result.message}"
                )
                return None
        except asyncio.TimeoutError:
            logger.warning(
                f"Archiving oversized result timed out (>{_ARCHIVE_WRITE_TIMEOUT_SECONDS}s, fallback to plain truncation): "
                f"session={self._session_id}, tool={tool_name}, chars={len(raw_text)}"
            )
            return None
        except Exception as e:
            logger.warning(
                f"Archiving oversized result raised an error (fallback to plain truncation): session={self._session_id}, "
                f"tool={tool_name}, chars={len(raw_text)}, err={e}"
            )
            return None

        logger.info(
            f"Oversized result archived: session={self._session_id}, tool={tool_name}, "
            f"{len(raw_text)} chars -> {filepath}"
        )
        return filepath
