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

"""技能中心共享长度与文本清洗限制常量。

供创建/草稿提炼及服务门面共同引用，避免主模块与 Mixin 循环导入。
"""
import re

_MAX_BODY_CHARS = 32_000
# 对话提炼: 回答下限(内容不足不提炼)/送审截断(控制成本)/LLM硬超时(秒)
_MIN_ANSWER_CHARS = 40
_MAX_ANSWER_CHARS = 8_000
_MAX_QUESTION_CHARS = 2_000
_EXTRACTION_TIMEOUT_SECONDS = 20
# 送审文本控制字符清洗(保留\n\t)——会话消息可能残留历史工具输出字符,
# 直接进LLM请求体会破坏JSON序列化(与routine_service同因)
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
