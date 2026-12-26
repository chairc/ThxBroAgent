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

"""记忆 token 压力：上限检查与压缩压力预测。"""
from typing import Any, Dict
from app.domain.memory.models.memory.core import (
    _CRITICAL_THRESHOLD,
    _PROACTIVE_COMPRESS_THRESHOLD,
    _REACTIVE_COMPRESS_THRESHOLD,
)


class MemoryPressureMixin:
    """记忆 token 压力：上限检查与压缩压力预测。"""

    def check_token_limit(self, token_counter: Any, context_window: int, threshold: float = 0.7) -> bool:
        """判断是否接近上下文窗口阈值（基于 token 计数）

        与 should_compress/is_context_overflow（基于消息条数）并存，
        token 优先触发压缩，消息条数作为兜底。
        token_counter 为 None 时直接返回 False，兼容未注入场景。

        Args:
            token_counter: TokenCounter 实例（tiktoken）
            context_window: 模型上下文窗口大小(token)
            threshold: 触发阈值比例，默认 0.7（达到 70% 时触发压缩）
        """
        if token_counter is None or context_window <= 0:
            return False
        try:
            current_tokens = token_counter.count_messages(self.messages)
            return current_tokens >= context_window * threshold
        except Exception:
            # tiktoken 异常时不阻断主流程，降级到消息条数判断
            return False

    def predict_token_pressure(
            self, token_counter: Any, context_window: int, pending_tokens: int = 0,
    ) -> Dict[str, Any]:
        """预测token压力等级,指导主动压缩决策

        Args:
            token_counter: TokenCounter实例
            context_window: 上下文窗口大小
            pending_tokens: 即将加入的消息预估token数(如工具结果)

        Returns:
            {
                "current_ratio": float,       # 当前使用比例
                "projected_ratio": float,     # 预测比例(含pending)
                "pressure_level": str,        # safe | moderate | high | critical
                "should_proactive_compress": bool,  # 建议主动压缩
                "should_emergency_compress": bool,  # 建议紧急压缩
            }
        """
        safe_result = {
            "current_ratio": 0.0,
            "projected_ratio": 0.0,
            "pressure_level": "safe",
            "should_proactive_compress": False,
            "should_emergency_compress": False,
        }
        if token_counter is None or context_window <= 0:
            return safe_result
        try:
            current_tokens = token_counter.count_messages(self.messages)
            projected_tokens = current_tokens + pending_tokens
            current_ratio = current_tokens / context_window
            projected_ratio = projected_tokens / context_window

            level = "safe"
            proactive = False
            emergency = False

            if projected_ratio >= _CRITICAL_THRESHOLD:
                level = "critical"
                emergency = True
            elif projected_ratio >= _REACTIVE_COMPRESS_THRESHOLD:
                level = "high"
                proactive = True
            elif projected_ratio >= _PROACTIVE_COMPRESS_THRESHOLD:
                level = "moderate"
                proactive = True

            return {
                "current_ratio": round(current_ratio, 3),
                "projected_ratio": round(projected_ratio, 3),
                "pressure_level": level,
                "should_proactive_compress": proactive,
                "should_emergency_compress": emergency,
            }
        except Exception:
            return safe_result
