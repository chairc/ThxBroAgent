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

"""知识文档分块器: 段落优先 + 尺寸滑窗 + 重叠

设计要点:
- 优先按空行分段落组, 短段落合并成块(保持语义完整), 超长段落滑窗切分
- 相邻块保留 overlap 字符重叠, 降低关键信息被块边界截断的概率
- 纯函数无IO, 便于单测

Dify 对齐扩展:
- 分段标识符 delimiter(默认换行) + 文本预处理规则(连续空白折叠/删除URL与邮箱)
- 父子分段: paragraph(子块命中返回父段落) / fulltext(整篇作父块直接检索, 超10000 tokens截断)
"""
import re
from typing import List, Optional, Sequence, Tuple

# 默认分块参数(对齐 Dify 默认值)
DEFAULT_MAX_CHUNK_CHARS = 1024  # 单块目标上限(字符)
DEFAULT_OVERLAP_CHARS = 50      # 相邻块重叠(字符), 须小于上限
DEFAULT_DELIMITER = "\n"        # 默认分段标识符(换行)

# 滑窗步进下限保护: 重叠过大时退化为重叠=max-1, 避免死循环
_MIN_STEP_CHARS = 1

# 全文模式父块 token 上限(Dify: 超过10000 tokens自动截断)
MAX_PARENT_TOKENS = 10000
# 混合中英文 token 粗估: 平均约2字符/token(中文≈1, 英文≈4)
_CHARS_PER_TOKEN = 2
_PARENT_TRUNCATE_SUFFIX = "\n…(父块超过10000 tokens, 已自动截断)"

# 预处理规则标识(与前端/领域模型取值一致)
RULE_REMOVE_EXTRA_SPACES = "remove_extra_spaces"
RULE_REMOVE_URLS_EMAILS = "remove_urls_emails"

# URL 与电子邮件匹配(预编译, 预处理阶段可选启用)
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_MULTI_SPACE_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{2,}")


def split_paragraphs(text: str) -> List[str]:
    """按空行将文本切分为段落(保留段内换行, 丢弃纯空白段)

    Args:
        text: 文本内容
    """
    paragraphs = []
    for raw in text.split("\n\n"):
        stripped = raw.strip()
        if stripped:
            paragraphs.append(stripped)
    return paragraphs


def preprocess_text(text: str, rules: Optional[Sequence[str]]) -> str:
    """按预处理规则清洗文本(Dify 文本域处理规则)

    Args:
        text: 原文
        rules: 规则标识列表; 空/None 表示不清洗
            - remove_extra_spaces: 折叠连续空格/制表符为单个空格, 连续换行折叠为单个换行
            - remove_urls_emails: 删除全部 URL 与电子邮件地址

    Returns:
        清洗后的文本(去首尾空白)
    """
    cleaned = text or ""
    rule_set = set(rules or [])
    if RULE_REMOVE_URLS_EMAILS in rule_set:
        cleaned = _URL_RE.sub(" ", cleaned)
        cleaned = _EMAIL_RE.sub(" ", cleaned)
    if RULE_REMOVE_EXTRA_SPACES in rule_set:
        cleaned = _MULTI_SPACE_RE.sub(" ", cleaned)
        cleaned = _MULTI_NEWLINE_RE.sub("\n", cleaned)
    return cleaned.strip()


def split_by_delimiter(text: str, delimiter: str = DEFAULT_DELIMITER) -> List[str]:
    """按分段标识符切分文本(丢弃纯空白片段)

    delimiter 为空或文本不含该分隔符时, 整体作为单个单元返回。

    Args:
        text: 文本内容
        delimiter: 分隔符
    """
    if not text:
        return []
    if not delimiter:
        stripped = text.strip()
        return [stripped] if stripped else []
    parts = [part.strip() for part in text.split(delimiter)]
    return [part for part in parts if part]


def _sliding_windows(text: str, max_chars: int, overlap: int) -> List[str]:
    """对超长文本按固定窗口+重叠切分(步进=窗口-重叠, 带下限保护)"""
    step = max(max_chars - overlap, _MIN_STEP_CHARS)
    windows = []
    start = 0
    length = len(text)
    while start < length:
        window = text[start:start + max_chars].strip()
        if window:
            windows.append(window)
        if start + max_chars >= length:
            break
        start += step
    return windows


def chunk_general(
        text: str,
        delimiter: str = DEFAULT_DELIMITER,
        max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
        overlap: int = DEFAULT_OVERLAP_CHARS,
) -> List[str]:
    """按分段标识符切分单元, 再合并/滑窗为不超限的分块

    策略:
    1. 空文本返回空列表;
    2. 先按 delimiter 拆分为语义单元(段落/句子);
    3. 顺序组装: 当前块加入新单元不超限则合并, 超限则落盘当前块再开新块;
    4. 单单元自身超限时对该单元滑窗切分(带 overlap)。

    Args:
        text: 文本内容
        delimiter: 分隔符
        max_chars: 最大字符数
        overlap: 重叠长度
    """
    if not text or not text.strip():
        return []

    # 参数保护: 非法值回退默认(防御LLM/调用方误传)
    max_chars = max(int(max_chars), 1)
    overlap = min(max(int(overlap), 0), max_chars - 1)

    units = split_by_delimiter(text, delimiter)
    if not units:
        return []

    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for unit in units:
        # 1.超长单元: 先落盘当前累积块, 再对该单元滑窗切分
        if len(unit) > max_chars:
            if current:
                chunks.append("\n".join(current))
                current, current_len = [], 0
            chunks.extend(_sliding_windows(unit, max_chars, overlap))
            continue

        # 2.常规单元: 不超限则合并, 超限则先落盘当前块
        extra = len(unit) + (1 if current else 0)  # 单元间分隔符
        if current and current_len + extra > max_chars:
            chunks.append("\n".join(current))
            current, current_len = [], 0
            extra = len(unit)
        current.append(unit)
        current_len += extra

    if current:
        chunks.append("\n".join(current))

    return chunks


def truncate_to_tokens(text: str, max_tokens: int = MAX_PARENT_TOKENS) -> str:
    """按 token 粗估截断文本(全文模式父块上限保护)

    混合中英文按 _CHARS_PER_TOKEN 粗估, 超限时截断并追加提示后缀。

    Args:
        text: 文本内容
        max_tokens: 最大令牌数
    """
    if not text:
        return ""
    max_chars = max(int(max_tokens), 1) * _CHARS_PER_TOKEN
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + _PARENT_TRUNCATE_SUFFIX


def chunk_parent_child(
        text: str,
        parent_child_mode: str = "paragraph",
        delimiter: str = DEFAULT_DELIMITER,
        max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
        overlap: int = DEFAULT_OVERLAP_CHARS,
) -> List[Tuple[str, str]]:
    """父子分段: 返回 (子块正文, 父块正文) 列表

    - fulltext: 整篇文档作为父块并直接检索(超10000 tokens截断), 子块=父块;
    - paragraph: 按分隔符拆父段落, 父段落内再按 max_chars 拆子块;
      命中子块后返回其父段落全文。

    Args:
        text: 文本内容
        parent_child_mode: 父子分块模式
        delimiter: 分隔符
        max_chars: 最大字符数
        overlap: 重叠长度
    """
    if not text or not text.strip():
        return []

    if parent_child_mode == "fulltext":
        parent = truncate_to_tokens(text.strip())
        return [(parent, parent)]

    result: List[Tuple[str, str]] = []
    for paragraph in split_by_delimiter(text, delimiter):
        parent = truncate_to_tokens(paragraph)
        children = chunk_general(parent, "\n", max_chars, overlap) or [parent]
        for child in children:
            result.append((child, parent))
    return result


def chunk_text(
        text: str,
        max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
        overlap: int = DEFAULT_OVERLAP_CHARS,
) -> List[str]:
    """将文档文本切分为知识分块序列(兼容旧调用: 按空行分段落)

    策略:
    1. 空文本返回空列表;
    2. 按空行切段落后顺序组装: 当前块加入新段落不超限则合并(段间补换行),
       超限则先落盘当前块再开新块;
    3. 单段落自身超限(>max_chars)时对该段落滑窗切分;
    4. overlap 仅作用于滑窗切分(段落合并天然保持语义边界, 无需重叠)。

    Args:
        text: 文档原文
        max_chars: 单块字符上限(>=1)
        overlap: 滑窗重叠字符数(0 <= overlap < max_chars)

    Returns:
        分块列表(保序, 每块非空); 输入无有效内容时返回空列表
    """
    if not text or not text.strip():
        return []

    # 参数保护: 非法值回退默认(防御LLM/调用方误传)
    max_chars = max(int(max_chars), 1)
    overlap = min(max(int(overlap), 0), max_chars - 1)

    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for paragraph in split_paragraphs(text):
        # 1.超长段落: 先落盘当前累积块, 再对段落滑窗切分
        if len(paragraph) > max_chars:
            if current:
                chunks.append("\n\n".join(current))
                current, current_len = [], 0
            chunks.extend(_sliding_windows(paragraph, max_chars, overlap))
            continue

        # 2.常规段落: 不超限则合并, 超限则先落盘当前块
        extra = len(paragraph) + (1 if current else 0)  # 段间换行符
        if current and current_len + extra > max_chars:
            chunks.append("\n\n".join(current))
            current, current_len = [], 0
            extra = len(paragraph)
        current.append(paragraph)
        current_len += extra

    if current:
        chunks.append("\n\n".join(current))

    return chunks