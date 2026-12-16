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

"""技能提炼建议判定

由轻量LLM判断本轮「问题+最终回答」是否值得沉淀为可复用的技能。
前端仅在判定为 true 时才展示"是否提炼为技能"问询, 避免问候/常识问答
等一次性对话也弹出提炼入口。

设计要点:
- 仅复杂任务链路(经Planner执行的轮次)调用; 问候/简单问答走直答链路, 天然不进入
- 轻量LLM(thinking=disabled) + 短超时, 失败/超时一律降级为"不提示"
- 输出严格JSON, 非严格输出时按关键词容错解析
"""
import asyncio
import json
import logging
from typing import Optional, TYPE_CHECKING

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language

if TYPE_CHECKING:
    from app.domain.ports.llm.llm import LLM

logger = logging.getLogger(__name__)

# 判定超时(秒): 失败降级为不提示, 不阻塞主链路
_JUDGE_TIMEOUT = 4.0
# 最小长度门槛: 过短的问题/回答必然不是可复用方法
_MIN_QUESTION_LEN = 4
_MIN_ANSWER_LEN = 120

_JUDGE_PROMPT_ZH = """判断下面这轮问答是否值得沉淀为可复用的「技能」。

满足条件(需全部满足):
1. 用户提出的是具体的、可复现的任务或操作(如文档处理、数据处理、格式转换、流程化操作);
2. 回答给出了可复用的方法、步骤或工具用法, 而不是一次性事实、闲聊或常识问答。

不满足的典型: 打招呼、闲聊、常识问答、单句事实查询、纯观点讨论、简单算术。

用户问题:
{question}

助手回答:
{answer}

仅输出 JSON: {{"extractable": true}} 或 {{"extractable": false}}"""

_JUDGE_PROMPT_EN = """Decide whether the following question-answer turn is worth distilling into a reusable "skill".

It qualifies only if ALL conditions hold:
1. The user asked for a concrete, reproducible task or operation (e.g. document processing, data processing, format conversion, workflow operations);
2. The answer provides a reusable method, steps, or tool usage rather than a one-off fact, chit-chat, or general-knowledge Q&A.

Typical non-qualifying cases: greetings, chit-chat, general knowledge Q&A, single-fact lookup, pure opinion discussion, simple arithmetic.

User question:
{question}

Assistant answer:
{answer}

Output JSON only: {{"extractable": true}} or {{"extractable": false}}"""


async def should_suggest_skill_extraction(
        question: str,
        answer: str,
        llm: Optional["LLM"] = None,
) -> bool:
    """判断本轮回答是否值得提示"提炼为技能"

    Args:
        question: 用户本轮问题原文
        answer: 本轮最终回答全文
        llm: 轻量LLM实例(缺省/超时/异常时返回False)

    Returns:
        True=建议展示提炼问询; False=不展示
    """
    q = (question or "").strip()
    a = (answer or "").strip()
    if llm is None or len(q) < _MIN_QUESTION_LEN or len(a) < _MIN_ANSWER_LEN:
        return False

    try:
        # 判定提示词按问答素材语言选择；开关关闭或中文素材沿用中文母版
        language = (
            resolve_working_language(f"{q}\n{a}") if is_reply_language_enabled() else None
        )
        template = pick_localized(_JUDGE_PROMPT_ZH, _JUDGE_PROMPT_EN, language)
        response = await asyncio.wait_for(
            llm.invoke(
                messages=[{
                    "role": "user",
                    "content": template.format(question=q[:1000], answer=a[:3000]),
                }],
                tools=None,
                response_format=None,
            ),
            timeout=_JUDGE_TIMEOUT,
        )
        raw = (response.get("content") or "").strip().lower()
        if not raw:
            return False
        try:
            data = json.loads(raw)
            suggested = bool(data.get("extractable"))
        except Exception:
            # 容错: 模型未严格输出JSON时按关键词判定
            suggested = (
                '"extractable": true' in raw
                or '"extractable":true' in raw
                or raw.startswith("true")
            )
        logger.info(f"Skill extraction judgment: suggested={suggested}, question='{q[:40]}'")
        return suggested
    except asyncio.TimeoutError:
        logger.debug("Skill extraction judgment timed out (no prompt as fallback)")
        return False
    except Exception as e:
        logger.debug(f"Skill extraction judgment failed (no prompt as fallback): {e}")
        return False
