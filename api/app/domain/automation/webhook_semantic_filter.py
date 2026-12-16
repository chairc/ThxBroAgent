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

"""Q4-C二级语义过滤: webhook事件"是否需要任务行动"轻量判定

定位: 同源限流(B2)防"量"的风暴,本过滤防"质"的噪音——心跳/巡检完成/
无变化类事件频繁触发同一任务,每次都新建会话纯属资源浪费。

设计原则(对齐Watchdog/task_type_classifier轻量调用范式):
- 关键词快路径: 空事件/显式无变化信号直接放行或拦截,零LLM调用
- fast档单次invoke纯文本判定(预期<2s,硬超时8s)
- fail-open: LLM不可用/超时/解析失败一律放行——过滤组件故障绝不阻断
  合法触发(与B2限流降级哲学一致)
"""
import asyncio
import logging
from typing import Optional, Tuple

from app.domain.ports.llm.llm import LLM
from app.core.features import is_reply_language_enabled
from app.domain.agents.language import resolve_working_language

logger = logging.getLogger(__name__)

# 语义判定LLM硬超时(秒): webhook同步响应路径,超时即放行不拖慢调用方
_SEMANTIC_TIMEOUT_SECONDS = 8

# 拦截判定词(LLM输出含其一即视为"无需行动",中英双轨)
_SKIP_MARKERS = ("忽略", "无需", "skip", "ignore", "no_action")
# 放行判定词
_ACT_MARKERS = ("行动", "执行", "act", "execute", "yes")


class WebhookSemanticFilter:
    """webhook事件语义过滤器(fast档LLM判定,fail-open)"""

    def __init__(self, llm: Optional[LLM] = None) -> None:
        """构造函数

        Args:
            llm: 轻量判定LLM(fast→planner→main档位由调用方解析);None时
                恒放行(开关虽开但无可用LLM,过滤不生效)
        """
        self._llm = llm

    async def should_act(
            self, task_name: str, task_message: str, payload_text: str,
    ) -> Tuple[bool, str]:
        """判定事件是否需要触发任务执行

        Args:
            task_name: 任务名(判定上下文)
            task_message: 任务指令(判定上下文,截断防膨胀)
            payload_text: 事件数据文本(截断防膨胀)

        Returns:
            (是否行动, 原因): 行动=True放行触发;False=事件被过滤跳过;
            原因供执行记录/日志观测(被过滤事件的落库依据)
        """
        payload_text = (payload_text or "").strip()
        if not payload_text:
            return True, "空事件数据,默认放行"
        if self._llm is None:
            return True, "无可用判定LLM,放行"

        from app.domain.agents.prompts.fragments import (
            WEBHOOK_SEMANTIC_FILTER_PROMPT_ZH,
            WEBHOOK_SEMANTIC_FILTER_PROMPT_EN,
        )
        # 判定提示词按任务指令语言选择；开关关闭或中文指令沿用中文母版
        language = resolve_working_language(task_message) if is_reply_language_enabled() else None
        template = (
            WEBHOOK_SEMANTIC_FILTER_PROMPT_ZH
            if language in (None, "zh")
            else WEBHOOK_SEMANTIC_FILTER_PROMPT_EN
        )
        prompt = template.format(
            task_name=task_name[:50],
            task_message=task_message[:500],
            payload=payload_text[:1000],
        )
        try:
            response = await asyncio.wait_for(
                self._llm.invoke(
                    messages=[{"role": "user", "content": prompt}],
                    tools=None,
                    response_format=None,
                ),
                timeout=_SEMANTIC_TIMEOUT_SECONDS,
            )
            raw = (response.get("content") or "").strip().lower()
            if any(marker in raw for marker in _SKIP_MARKERS):
                return False, f"语义判定无需行动: {raw[:80]}"
            if any(marker in raw for marker in _ACT_MARKERS):
                return True, "语义判定需要行动"
            # 输出不可解析: 放行(fail-open)
            return True, f"判定输出不可解析,放行: {raw[:80]}"
        except asyncio.TimeoutError:
            return True, "语义判定超时,放行"
        except Exception as e:
            logger.warning(f"webhook semantic filter evaluation error (fail-open): task={task_name}, err={e}")
            return True, f"语义判定异常,放行: {str(e)[:80]}"
