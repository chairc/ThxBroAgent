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

"""CJK bigram 分词器(纯Python, Hermes libfts5_cjk 思想的等价实现)

设计要点(借鉴 Hermes hermes_state_fts.py 自研 cjk_unicode61 分词器):
- CJK 连续段 → 重叠二元组(bigram), 解决中文1-2字词在默认分词下召回退化为全表扫的问题
- 拉丁/数字连续段 → 小写整词(保留完整语义, 如"api"/"v2")
- 单个CJK字符段(前后均非CJK)保留单字, 避免短词丢失
- 索引与查询必须使用同一实现(双端一致), 输出仅含 [a-z0-9一-鿿],
  保证 to_tsquery 拼接无语法注入面
"""
import re
import unicodedata
from typing import List

# CJK统一表意文字(含扩展A) + 兼容表意文字, 与Hermes cjk分词器的覆盖范围对齐
_CJK_RANGES = (
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0x3400, 0x4DBF),    # CJK Unified Ideographs Extension A
    (0xF900, 0xFAFF),    # CJK Compatibility Ideographs
)

# 拉丁字母+数字连续段(用于整词提取)
_ALNUM_RE = re.compile(r"[a-zA-Z0-9]+")

# 最终token白名单(入库/入查询的安全字符集)
_TOKEN_SAFE_RE = re.compile(r"^[a-z0-9\u4e00-\u9fff]+$")


def _is_cjk(char: str) -> bool:
    """判断单个字符是否为CJK表意文字"""
    code = ord(char)
    return any(start <= code <= end for start, end in _CJK_RANGES)


def _normalize(text: str) -> str:
    """规范化输入: NFKC折叠全角/兼容字符 + 小写拉丁"""
    return unicodedata.normalize("NFKC", text).lower()


def tokenize(text: str) -> List[str]:
    """将文本切分为FTS检索token序列

    规则:
    1. NFKC规范化+小写后扫描;
    2. CJK连续段(长度n): n>=2时输出重叠bigram, n==1时输出单字;
    3. 拉丁/数字连续段: 输出整词;
    4. 其他字符(标点/空白)作为分段边界跳过;
    5. 输出按出现顺序去重(同token重复对FTS无增益, 减少索引体积)。

    Args:
        text: 任意输入文本(可为空)

    Returns:
        token列表(保序去重), 空输入返回空列表
    """
    if not text:
        return []

    normalized = _normalize(text)
    tokens: List[str] = []
    seen: set = set()

    def _emit(token: str) -> None:
        if token and token not in seen and _TOKEN_SAFE_RE.match(token):
            seen.add(token)
            tokens.append(token)

    i, length = 0, len(normalized)
    while i < length:
        char = normalized[i]
        if _is_cjk(char):
            # CJK连续段: 提取整段后生成重叠bigram
            j = i + 1
            while j < length and _is_cjk(normalized[j]):
                j += 1
            segment = normalized[i:j]
            if len(segment) == 1:
                _emit(segment)
            else:
                for k in range(len(segment) - 1):
                    _emit(segment[k:k + 2])
            i = j
        else:
            # 拉丁/数字连续段: 整词输出
            match = _ALNUM_RE.match(normalized, i)
            if match:
                _emit(match.group())
                i = match.end()
            else:
                i += 1

    return tokens


def join_tokens(tokens: List[str], separator: str = " ") -> str:
    """将token序列拼接为FTS输入文本

    Args:
        tokens: tokenize()的输出
        separator: 分隔符(索引用空格, OR查询用" | ")

    Returns:
        拼接后的字符串(空token列表返回空串)
    """
    return separator.join(tokens)
