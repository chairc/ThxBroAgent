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

"""最终答复交付JSON泄漏清洗与载荷恢复

背景(会话24008e50/10ea58f0实证):
- ReActAgent步骤执行全程json_object模式, 工具交付schema为
  {"success": bool, "result": str, "attachments": [str]}
- summarize阶段LLM存在两类泄漏输出:
  a) 上下文模仿: 把交付schema复述进自然语言正文(低概率输出漂移)
  b) 混合输出: "执行轨迹正文 + 末尾{message,attachments}", 整体JSON解析失败后
     降级为raw_content全文, 轨迹与泄漏块一并进入最终答复
- 泄漏块本身可能不合规(result值内裸换行/裸引号), 导致严格json解析失败、
  花括号平衡扫描字符串状态污染(块边界跨块吞并), 两者均无法定位泄漏块

策略(确定性工程清洗, 不依赖LLM遵从):
- 候选提取双通道: 行级锚点(pretty-printed块`{`/`}`独占行, 边界稳定不受
  字符串状态污染) + 花括号平衡扫描(紧凑单行泄漏补充), 区间重叠去重
- 解析容错: strict=False容忍JSON字符串值内控制字符(裸换行)
- 解析失败的锚点块: 块首键已校验为schema特征键, 块内能提取路径样附件时
  仍按文本特征剥离(不依赖解析成功)
- schema判定: 交付形态(success/result/attachments至少2键)或消息形态
  (message+attachments且attachments为非空文件路径数组), 不误伤普通数据JSON
- 剥离块中attachments提升为正式附件(去重保序), result/message可兜底正文
- recover_message_payload: 供summarize整体解析失败后从混合文本恢复
  末尾{message,attachments}载荷, 替代raw_content全文降级
- 命令块剥离(会话69f627ac实证): summarize漂移把生成交付物的shell命令
  整段复述进最终message——形态为"正常叙述+超长heredoc命令混合体",
  不命中looks_like_shell_command短文本判据(超长/含#含空行/叙述开头)。
  strip_command_blocks确定性剥离heredoc命令段保留叙述正文;
  looks_like_command_blob判定残留/原始文本的命令污染(判废走兜底)。
"""
import json
import logging
import re
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# 交付schema特征键(success/result/attachments中命中至少N个即判定)
_DELIVERY_SCHEMA_KEYS = ("success", "result", "attachments")
_MIN_MATCHED_KEYS = 2
# 行级锚点: pretty-printed JSON块的开/闭括号独占行(允许尾随逗号)
_LINE_OPEN_RE = re.compile(r"^[ \t]*\{[ \t]*$")
_LINE_CLOSE_RE = re.compile(r"^[ \t]*\}[ \t]*,?[ \t]*$")
# 锚点块首键须为交付/消息schema特征键(防误伤普通多行JSON)
_LINE_FIRST_KEY_RE = re.compile(
    r"""^[ \t]*"(?:success|result|message|attachments)"[ \t]*:"""
)
# 块内路径样附件字符串(用于解析失败时的文本级附件提取)
_PATH_STRING_RE = re.compile(r'"([^"\n]+)"')
# 剥离后残留的空行/空白标记行清理
_RESIDUAL_BLANK_RE = re.compile(r"\n{3,}")
# 泄漏块剥离后残留的空代码围栏(```json\n```形态, 中间已无内容)
_EMPTY_FENCE_RE = re.compile(r"```[A-Za-z0-9_-]*[ \t]*\n[ \t]*```(?:\n|$)")
_TRAILING_SECTIONS = ("文件交付", "交付内容", "已交付", "请查看", "交付文件")

# 命令样漂移输出检测(会话21503702/9843490e实锤): 多次紧急上下文压缩后,
# summarize LLM行为漂移输出shell命令原文(如"cd ... && ls -la ... && python3 -c ..."),
# 而非JSON总结,若直接作为最终消息交付,用户看到的是一段可执行命令而非结论。
# 判据(三重命中,避免误伤正常长文总结): ①短文本 ②以常见shell命令词开头
# ③无markdown结构(正常交付总结必含##标题或段落结构)
_SHELL_COMMAND_HEAD_PATTERN: re.Pattern = re.compile(
    r"^\s*(?:ls|cat|echo|cd|python3?|pip3?|head|tail|grep|find|wc|mkdir|cp|mv|rm|"
    r"df|du|chmod|chown|tar|unzip|curl|wget|sed|awk|which|export|source)\b"
)
# 长度上限对齐react步骤结果降级截取窗口(2000字符): 会话9843490e实锤
# 漂移命令约950字符(cd+ls多文件名+python3 -c内联脚本), 原上限500漏判
_COMMAND_DRIFT_MAX_LENGTH = 2000


def looks_like_shell_command(text: str) -> bool:
    """判断文本是否为命令样漂移输出(压缩后LLM输出漂移防御)

    用于summarize产出的最终交付文本判废(解析成功/载荷恢复/纯文本降级全路径
    统一收口)与flow层兜底摘要的步骤result判废: 命中则拒绝作为最终交付,
    走ErrorEvent→flow层步骤结果兜底(最后完成步骤的result质量远高于漂移文本)。

    Args:
        text: 文本内容
    """
    if not text or not text.strip():
        return False
    stripped = text.strip()
    if len(stripped) > _COMMAND_DRIFT_MAX_LENGTH:
        return False
    if "#" in stripped or "\n\n" in stripped:
        return False
    return bool(_SHELL_COMMAND_HEAD_PATTERN.match(stripped))


# 命令块泄漏防线(会话69f627ac实锤): 混合体形态("正常叙述+超长heredoc命令",
# 17K字符)下looks_like_shell_command三重判据(短文本/无#无空行/命令词开头)
# 全不命中,需要独立的确定性剥离与污染判定。
# heredoc开栏: <<'PY' / <<"PY" / <<PY(定界符为词字符,可选引号包裹)
_HEREDOC_OPEN_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
# 命令尾段残留: 裸参数数字行(如泄漏的工具超时参数300)
_BARE_NUMBER_RE = re.compile(r"^\d{1,6}$")
# 命令污染判定阈值: 命令特征行数量与占非空行比例双条件(防误伤提及命令的正常总结)
_COMMAND_LINE_MIN_COUNT = 3
_COMMAND_LINE_MIN_RATIO = 0.3


def _is_command_line(stripped_line: str) -> bool:
    """判定行是否为命令特征行(行首shell命令词,与命令样漂移头模式同源)"""
    return bool(_SHELL_COMMAND_HEAD_PATTERN.match(stripped_line))


def _is_command_tail(stripped_line: str) -> bool:
    """heredoc闭合后的命令尾行: 命令特征行或裸参数数字行"""
    return _is_command_line(stripped_line) or bool(_BARE_NUMBER_RE.match(stripped_line))


def strip_command_blocks(text: str) -> str:
    """剥离最终答复中泄漏的heredoc命令段(保留叙述正文)

    命令段定义: 命令行(行首shell命令词)携带heredoc开栏起,至闭合定界符
    独占行为止(未闭合则至文末),再延伸吞并其后的连续命令尾行(命令链行/
    裸参数数字行,段内空行仅在其后仍为命令尾行时并入)。
    叙述开栏约束(开栏行须命令词开头)保证正文提及heredoc不误伤。

    Args:
        text: 文本内容
    """
    if not text or "<<" not in text:
        return text
    lines = text.splitlines(keepends=True)
    kept: List[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        open_match = _HEREDOC_OPEN_RE.search(line)
        if open_match and _is_command_line(line.strip()):
            delimiter = open_match.group(2)
            # 扫描闭合定界符独占行(未闭合heredoc同样整段泄漏,吞至文末)
            j = i + 1
            while j < len(lines) and lines[j].strip() != delimiter:
                j += 1
            j = min(j + 1, len(lines))
            # 延伸连续命令尾行: 遇非命令正文行即止
            while j < len(lines):
                tail = lines[j].strip()
                if not tail:
                    # 空行仅在其后仍为命令尾行时并入段内(不吞正文分段空行)
                    k = j + 1
                    while k < len(lines) and not lines[k].strip():
                        k += 1
                    if k < len(lines) and _is_command_tail(lines[k].strip()):
                        j = k
                        continue
                    break
                if _is_command_tail(tail):
                    j += 1
                else:
                    break
            i = j
            continue
        kept.append(line)
        i += 1
    return "".join(kept)


def looks_like_command_blob(text: str) -> bool:
    """判定文本是否被命令块污染(heredoc泄漏或命令特征行双阈值命中)

    与looks_like_shell_command(整条消息即短命令)互补,覆盖叙述+命令
    混合体与超长命令文本;供最终交付剥离后的残留判废与flow层兜底
    摘要的步骤result判废,命中走步骤结果兜底。

    Args:
        text: 文本内容
    """
    if not text:
        return False
    lines = [stripped for stripped in (ln.strip() for ln in text.splitlines()) if stripped]
    if not lines:
        return False
    if any(
        _HEREDOC_OPEN_RE.search(line) and _is_command_line(line)
        for line in lines
    ):
        return True
    command_lines = sum(1 for line in lines if _is_command_line(line))
    return (
        command_lines >= _COMMAND_LINE_MIN_COUNT
        and command_lines / len(lines) >= _COMMAND_LINE_MIN_RATIO
    )


def _is_path_like(value: str) -> bool:
    """判定字符串是否为文件路径样(含路径分隔符与扩展名), 用于消息形态防误伤"""
    return isinstance(value, str) and "/" in value and "." in value


def _string_list(value) -> List[str]:
    """归一化为字符串列表(单字符串/列表宽容, 非法元素过滤)"""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def _parse_lenient(snippet: str) -> Optional[Dict]:
    """宽容解析JSON对象: strict=False容忍字符串值内控制字符(裸换行)

    Returns:
        解析后的dict; 非对象或解析失败返回None
    """
    try:
        obj = json.loads(snippet, strict=False)
    except (json.JSONDecodeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def _is_message_schema(obj: Dict) -> bool:
    """消息形态判定: message+attachments且attachments为非空文件路径数组

    对应MessageEvent序列化/SUMMARIZE输出schema泄漏(会话10ea58f0形态#4)。
    attachments路径特征校验防止误伤用户展示的普通数据JSON。
    """
    atts = obj.get("attachments")
    if not isinstance(obj.get("message"), str) or not isinstance(atts, list):
        return False
    return len(atts) > 0 and all(
        isinstance(a, str) and _is_path_like(a) for a in atts
    )


def _is_leak_schema(obj: Dict) -> bool:
    """判定解析后的对象(保证为dict, 见_parse_lenient)是否为泄漏的交付/消息schema"""
    if sum(1 for k in _DELIVERY_SCHEMA_KEYS if k in obj) >= _MIN_MATCHED_KEYS:
        return True
    return _is_message_schema(obj)


def _extract_balanced_json_candidates(text: str) -> List[Tuple[int, str]]:
    """花括号平衡扫描提取JSON对象候选(起始索引, 子串)

    遇到非法JSON即跳过该花括号起点(不中断扫描), 保证鲁棒。
    注意: 值内裸引号会污染字符串状态导致块边界错乱, 故仅作补充通道。
    """
    candidates = []
    start = text.find("{")
    while start != -1:
        depth, in_str, escape = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidates.append((start, text[start:i + 1]))
                    break
        start = text.find("{", start + 1)
    return candidates


def _extract_anchored_blocks(text: str) -> List[Tuple[int, int, str]]:
    """行级锚点提取pretty-printed JSON块(起始偏移, 结束偏移, 块文本)

    锚点特征: `{`独占行开始, 下一非空行首键为schema特征键, 至`}`独占行结束。
    行级边界不受字符串状态污染, 是泄漏块(实测均为pretty-printed多行形态)
    的主提取通道。
    """
    blocks: List[Tuple[int, int, str]] = []
    lines = text.splitlines(keepends=True)
    offset = 0
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\r\n")
        if not _LINE_OPEN_RE.match(line):
            offset += len(lines[i])
            i += 1
            continue
        # 下一非空行须以schema特征键开头
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines) or not _LINE_FIRST_KEY_RE.match(lines[j].rstrip("\r\n")):
            offset += len(lines[i])
            i += 1
            continue
        # 向后扫描闭合`}`独占行
        close = None
        for k in range(j, len(lines)):
            if _LINE_CLOSE_RE.match(lines[k].rstrip("\r\n")):
                close = k
                break
        if close is None:
            offset += len(lines[i])
            i += 1
            continue
        start = offset
        end = start + sum(len(lines[m]) for m in range(i, close + 1))
        blocks.append((start, end, text[start:end]))
        offset = end
        i = close + 1
    return blocks


def _extract_block_paths(block: str) -> List[str]:
    """从解析失败的块文本中提取路径样附件(按原文顺序去重)"""
    seen = set()
    paths = []
    for value in _PATH_STRING_RE.findall(block):
        if _is_path_like(value) and value not in seen:
            seen.add(value)
            paths.append(value)
    return paths


def sanitize_delivery_json(text: str) -> Tuple[str, List[str]]:
    """清洗最终答复文本中泄漏的交付/消息JSON块

    Args:
        text: LLM生成的最终答复原文

    Returns:
        (清洗后文本, 泄漏块中提取的附件路径列表)
    """
    if not text or "{" not in text:
        return text, []

    # 双通道提取泄漏块区间: 行级锚点优先, 平衡扫描补充(区间重叠去重)
    # anchored标记: 锚点块首键已校验, 解析失败时仍可按文本特征兜底剥离
    spans: Dict[Tuple[int, int], Tuple[str, bool]] = {}
    for start, end, block in _extract_anchored_blocks(text):
        spans[(start, end)] = (block, True)
    for start, snippet in _extract_balanced_json_candidates(text):
        end = start + len(snippet)
        if not any(s < end and e > start for s, e in spans):
            spans[(start, end)] = (snippet, False)

    # 逐区间判定泄漏: 解析成功走schema判定, 失败的锚点块按文本特征兜底
    leaks: List[Tuple[int, int, List[str], str]] = []
    for (start, end), (block, anchored) in sorted(spans.items()):
        obj = _parse_lenient(block)
        if obj is not None:
            if not _is_leak_schema(obj):
                continue
            attachments = _string_list(obj.get("attachments"))
            fallback = ""
            for key in ("result", "message"):
                value = obj.get(key)
                if isinstance(value, str) and value.strip():
                    fallback = value
                    break
            leaks.append((start, end, attachments, fallback))
        elif anchored:
            # 解析失败(值内裸引号等): 锚点块首键已校验, 能提取路径附件即剥离
            paths = _extract_block_paths(block)
            if paths:
                leaks.append((start, end, paths, ""))

    if not leaks:
        return text, []

    # 按原文顺序收集附件与兜底正文(保证交付顺序自然)
    extracted_attachments: List[str] = []
    fallback_body = ""
    for _, _, attachments, fallback in leaks:
        extracted_attachments.extend(attachments)
        if not fallback_body and fallback:
            fallback_body = fallback

    # 从后向前剥离文本, 保证索引不因文本缩短而失效
    for start, end, _, _ in reversed(leaks):
        text = text[:start] + text[end:]

    cleaned = _clean_residual(text)
    # 剥离后正文为空: 以result/message兜底, 避免整段答复丢失
    if not cleaned and fallback_body:
        cleaned = fallback_body.strip()

    logger.info(
        f"Final answer sanitized: stripped {len(leaks)} JSON leak blocks, "
        f"extracted {len(extracted_attachments)} attachments"
    )
    return cleaned, extracted_attachments


def recover_message_payload(text: str) -> Tuple[Optional[str], List[str]]:
    """从混合文本中恢复末尾{message, attachments}载荷

    summarize整体JSON解析失败时(LLM输出"轨迹正文+末尾JSON"混合体),
    优先以恢复的message作为最终答复, 替代raw_content全文降级
    (会话10ea58f0: 降级正文含完整执行轨迹与多个交付JSON泄漏块)。

    Args:
        text: LLM原始输出(混合文本)

    Returns:
        (message正文, attachments列表); 未能恢复返回(None, [])
    """
    if not text or "{" not in text:
        return None, []

    # 候选块: 行级锚点块+平衡扫描块合并, 末尾优先
    blocks: List[str] = []
    seen_spans: List[Tuple[int, int]] = []
    for start, end, block in _extract_anchored_blocks(text):
        blocks.append(block)
        seen_spans.append((start, end))
    for start, snippet in _extract_balanced_json_candidates(text):
        end = start + len(snippet)
        if not any(s < end and e > start for s, e in seen_spans):
            blocks.append(snippet)

    for block in reversed(blocks):
        obj = _parse_lenient(block)
        if obj is not None and _is_message_schema(obj):
            message = obj["message"]
            if message.strip():
                return message, _string_list(obj.get("attachments"))
    return None, []


def _clean_residual(text: str) -> str:
    """清理剥离后的残留: 空代码围栏、尾部孤立小节标题与多余空行"""
    stripped = _EMPTY_FENCE_RE.sub("", text.rstrip())
    # 尾部裸露的交付小节标题(其正文JSON已被剥离)回退移除
    while True:
        for marker in _TRAILING_SECTIONS:
            tail = stripped.rstrip()
            if tail.endswith(marker):
                stripped = tail[: -len(marker)].rstrip()
                break
        else:
            break
    return _RESIDUAL_BLANK_RE.sub("\n\n", stripped).strip()