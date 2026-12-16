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

"""经济模式关键词提取器: 本地分词 + 词频, 零 LLM 调用/零 token 消耗

与 cjk_tokenizer 同源的扫描规则, 但保留词频(去重交给排序阶段),
用于经济模式下为每个分块生成最多 10 个检索关键词。
"""
import re
import unicodedata
from collections import Counter
from typing import List

# 经济模式每块关键词数量(对齐 Dify)
ECONOMY_KEYWORD_COUNT = 10

_CJK_RANGES = (
    (0x4E00, 0x9FFF),
    (0x3400, 0x4DBF),
    (0xF900, 0xFAFF),
)
_ALNUM_RE = re.compile(r"[a-zA-Z0-9]+")
_SAFE_RE = re.compile(r"^[a-z0-9\u4e00-\u9fff]{2,}$")

# 高频无意义中文二元组(轻量停用词, 避免关键词被虚词占满)
_STOP_BIGRAMS = {
    "的的", "了了", "是是", "我们", "你们", "他们", "这个", "那个",
    "可以", "以及", "并且", "但是", "因为", "所以", "如果", "然后",
}


def _is_cjk(char: str) -> bool:
    code = ord(char)
    return any(start <= code <= end for start, end in _CJK_RANGES)


def extract_keywords(text: str, top_n: int = ECONOMY_KEYWORD_COUNT) -> List[str]:
    """提取文本关键词(本地分词 + 词频)

    规则:
    1. NFKC 规范化并转小写;
    2. CJK 连续段生成重叠二元组(单字段保留单字);
    3. 拉丁/数字连续段保留整词;
    4. 过滤长度<2 与轻量停用词, 按词频降序取前 top_n 个。

    Args:
        text: 分块正文
        top_n: 关键词数量上限(默认10)

    Returns:
        关键词列表(按词频降序, 去重保序; 空文本返回空列表)
    """
    if not text or not text.strip():
        return []

    normalized = unicodedata.normalize("NFKC", text).lower()
    counts: Counter = Counter()
    i, length = 0, len(normalized)

    while i < length:
        char = normalized[i]
        if _is_cjk(char):
            j = i + 1
            while j < length and _is_cjk(normalized[j]):
                j += 1
            segment = normalized[i:j]
            if len(segment) == 1:
                counts[segment] += 1
            else:
                for k in range(len(segment) - 1):
                    counts[segment[k:k + 2]] += 1
            i = j
        else:
            match = _ALNUM_RE.match(normalized, i)
            if match:
                counts[match.group()] += 1
                i = match.end()
            else:
                i += 1

    ranked = [
        word for word, _ in counts.most_common()
        if _SAFE_RE.match(word) and word not in _STOP_BIGRAMS
    ]
    return ranked[:max(int(top_n), 1)]
