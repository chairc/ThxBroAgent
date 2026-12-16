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

"""查询意图分类器(简单问题快速通道)

判定用户消息属于以下类型:
- chitchat: 寒暄/问候/道谢/告别/闲聊
- simple_qa: 仅凭通用知识即可回答,无需联网/工具/文件/代码
- complex: 需要工具/多步执行/文件操作(默认,保守分类)

关键词规则按中英双语维护: 中文词表沿用子串匹配,英文词表按词边界匹配,
两套规则并列生效,任一命中即按对应类型处理;URL/文件硬信号与语言无关。

3层降级(与 task_type_classifier 同构):
- Layer 1: 关键词快路径(< 1ms) — 高置信度直接返回
- Layer 2: LLM 1-token 分类(200-500ms) — 仅短消息且关键词无法判定时调用
- Layer 3: complex 降级 — LLM 未传入/超时/失败时兜底

设计原则:
- 保守分类: 无法确定一律归 complex,宁可多走标准流程,不可误直答业务请求
- 上下文依赖消息(继续/重新生成/好的等)直接归 complex,防止续接任务被直答截断
- 带附件消息直接归 complex(直答通道不解析附件)
- LLM 分类仅对短消息启用,避免长消息额外增加一次调用
"""
import asyncio
import logging
import re
from typing import Optional, TYPE_CHECKING

from app.core.features import is_reply_language_enabled
from app.domain.agents.language import pick_localized, resolve_working_language

if TYPE_CHECKING:
    from app.domain.ports.llm.llm import LLM

logger = logging.getLogger(__name__)

QUERY_TYPE_CHITCHAT = "chitchat"
QUERY_TYPE_SIMPLE_QA = "simple_qa"
QUERY_TYPE_COMPLEX = "complex"

# 直答类型集合(供调用方判定是否走快速通道)
DIRECT_REPLY_QUERY_TYPES = frozenset({QUERY_TYPE_CHITCHAT, QUERY_TYPE_SIMPLE_QA})

# 归一化: 去除空白与常见标点,便于短句精确匹配
_NORMALIZE_PATTERN = re.compile(r"[\s,，.。!！?？~～、;；:：'\"“”‘’()（）\[\]【】]+")

# 寒暄精确匹配(归一化后)
_CHITCHAT_EXACT = frozenset({
    "你好", "您好", "你们好", "大家好", "在吗", "在不在",
    "谢谢", "谢谢你", "谢谢您", "多谢", "感谢", "感谢你", "感谢您",
    "再见", "拜拜", "早安", "早上好", "中午好", "晚上好",
    "hello", "hi", "hey", "thanks", "thankyou", "goodmorning",
    "goodafternoon", "goodevening", "bye", "goodbye",
})

# 寒暄前缀变体: 覆盖"你好呀/您好啊/hello"等
_CHITCHAT_PATTERN = re.compile(r"^(你好|您好|hello|hi|hey)[呀啊哦哈呢]*$")

# 英文寒暄补充(归一化后精确匹配): 与中文表并列,按需扩展
_CHITCHAT_EXACT_EN = frozenset({
    "howareyou", "howareyoudoing", "nicetomeetyou", "goodnight", "goodday",
    "seeyou", "takecare", "thankyouverymuch", "thanksalot",
})

# 英文寒暄前缀变体(raw 文本,小写): hi there / hello there
_CHITCHAT_PATTERN_EN = re.compile(r"^(hi|hello|hey)\s+there[!,.? ]*$")

# 自身/能力介绍类简单问答(归一化后精确匹配)
_SIMPLE_QA_EXACT = frozenset({
    "你是谁", "你叫什么", "你叫什么名字", "你是什么", "你是干什么的",
    "你能做什么", "你会做什么", "你有什么能力", "你能帮我做什么",
    "你可以做什么", "你能干什么", "你有什么功能",
    "介绍一下你自己", "介绍下你自己", "简单介绍一下你自己", "自我介绍",
})

# 英文自我介绍/能力类简单问答(归一化后精确匹配)
_SIMPLE_QA_EXACT_EN = frozenset({
    "whoareyou", "whatareyou", "whatisyourname", "whatsyourname",
    "whatcanyoudo", "whatdoyoudo", "whatareyourcapabilities",
    "introduceyourself", "tellmeaboutyourself",
})

# 通用概念解释短句: 如"什么是量子计算"
_SIMPLE_QA_PATTERN = re.compile(r"^什么是.{1,12}$")

# 上下文依赖消息: 必须结合前序任务/交付物理解,严禁直答
_CONTEXT_DEPENDENT_KEYWORDS = (
    "继续", "接着", "然后", "再来", "重新", "重试", "再试",
    "换个", "换一种", "换种", "按照上面", "按上面", "上面的",
    "刚才", "上一步", "上一个", "之前", "继续执行", "接着做", "接着干",
)

# 极短确认/否定回复(归一化后精确匹配): 通常是对上一轮提问的答复
_CONTEXT_DEPENDENT_EXACT = frozenset({
    "好", "好的", "好吧", "可以", "行", "嗯", "嗯嗯",
    "是", "对", "是的", "对的", "不对", "不是", "否",
    "ok", "okay", "yes", "no", "goon", "continue",
})

# 英文续接/重试短句(归一化后精确匹配): 与中文表并列,归一化会去掉空格
_CONTEXT_DEPENDENT_EXACT_EN = frozenset({
    "goahead", "next", "proceed", "continueplease", "retry", "tryagain", "again",
    "regenerate", "regenerateit", "redo", "startover", "keepgoing",
    "asabove", "asbefore", "sameasbefore", "previousstep", "laststep",
    "previousone", "lastone", "doit", "soundsgood",
})

# 执行类动作词: 命中即归 complex(需要工具或多步执行)
_COMPLEX_KEYWORDS = (
    "生成", "创建", "导出", "导入", "下载", "上传", "抓取", "爬取", "采集",
    "搜索", "检索", "查询", "统计", "分析", "报表", "图表", "可视化", "画图", "绘图",
    "代码", "脚本", "运行", "执行", "安装", "部署", "配置", "编译", "调试",
    "读取", "写入", "保存", "修改", "编辑", "删除", "重命名", "转换", "翻译",
    "打开网页", "访问网站", "登录", "点击", "截图", "浏览器", "爬虫",
    "邮件", "发送",
    # 实时/专业能力类: 需要联网或工具获取,直答易产生幻觉
    "天气", "新闻", "股票", "汇率", "实时", "最新", "几点",
    "帮我做", "帮我写", "帮我生成", "帮我分析", "帮我查", "帮我下载", "帮我整理",
)

# 英文执行类动作词: 按词边界匹配(raw 文本),避免 "reading" 命中 "read"
_EN_COMPLEX_KEYWORDS = (
    "generate", "create", "export", "import", "download", "upload", "scrape", "crawl",
    "search", "retrieve", "analyze", "analyse", "report", "chart", "graph", "visualize",
    "plot", "code", "script", "run", "execute", "install", "deploy", "configure",
    "compile", "debug", "read", "write", "save", "modify", "edit", "delete", "rename",
    "convert", "translate", "browse", "visit", "login", "log in", "click", "screenshot",
    "browser", "email", "send", "weather", "news", "stock", "exchange rate",
    "real-time", "latest", "what time", "summarize", "summarise", "schedule",
)
_EN_COMPLEX_PATTERN = re.compile(
    r"(?<![a-z0-9])(?:"
    + "|".join(sorted((re.escape(word) for word in _EN_COMPLEX_KEYWORDS), key=len, reverse=True))
    + r")(?![a-z0-9])"
)

# URL/文件格式硬信号(基于原始文本匹配,归一化会移除 : / . 等字符)
# 边界用前后断言而非\b: 中文字符在Python re中属\w, "report.xlsx文件"/"把excel整理"
# 这类中英混排下\b永不成立, 快路径漏判退化到LLM层(实测缺陷)
_URL_PATTERN = re.compile(r"(https?://|www\.)", re.IGNORECASE)
_FILE_EXT_PATTERN = re.compile(
    r"\.(xlsx?|docx?|pptx?|pdf|csv|txt|md|json|png|jpe?g|gif|zip|rar|tar|py|js|ts|html?|xml|ya?ml)(?![a-zA-Z0-9])",
    re.IGNORECASE,
)
_OFFICE_WORDS_PATTERN = re.compile(
    r"(?<![a-zA-Z0-9])(excel|ppt|word|csv|pdf|markdown)(?![a-zA-Z0-9])",
    re.IGNORECASE,
)

# LLM 分类仅对短消息启用(超长消息直接判 complex,避免多余调用)
_LLM_CLASSIFY_MAX_CHARS = 30

# LLM 分类超时(秒),超时降级到 complex
_LLM_CLASSIFY_TIMEOUT = 5.0

_LLM_CLASSIFY_PROMPT_ZH = """将以下用户消息分类,仅输出一个英文单词(不要其他内容):
- chitchat: 寒暄/问候/道谢/告别/闲聊,不需要任何信息或操作
- simple_qa: 仅凭通用知识即可直接回答,无需联网、工具、文件、代码或多步操作
- complex: 需要搜索、浏览器、数据处理、文件读写、代码执行、工具调用或多步完成

用户消息: {message}

分类(仅输出一个英文单词):"""

_LLM_CLASSIFY_PROMPT_EN = """Classify the following user message. Output exactly one English word (nothing else):
- chitchat: greetings, thanks, farewells, or small talk; no information or action needed
- simple_qa: answerable directly from general knowledge; no web access, tools, files, code, or multi-step work
- complex: requires search, browser, data processing, file read/write, code execution, tool calls, or multiple steps

User message: {message}

Classification (one English word only):"""


def _normalize(text: str) -> str:
    """归一化文本: 转小写并去除空白与常见标点"""
    return _NORMALIZE_PATTERN.sub("", text.strip().lower())


def classify_query_type(text: str, has_attachments: bool = False) -> Optional[str]:
    """关键词快路径分类(中英词表并列)

    优先级: 上下文依赖/附件/URL格式 > 寒暄 > 简单问答 > 执行类动作 > 无法判定

    Args:
        text: 用户消息文本
        has_attachments: 是否携带附件(附件场景一律走标准流程)

    Returns:
        chitchat/simple_qa/complex; 关键词无法高置信度判定时返回 None(交由 LLM 判定)
    """
    if has_attachments:
        return QUERY_TYPE_COMPLEX
    if not text or not text.strip():
        return QUERY_TYPE_COMPLEX

    normalized = _normalize(text)
    if not normalized:
        return QUERY_TYPE_COMPLEX

    # 1.上下文依赖消息/确认回复: 必须结合前序任务理解,走标准流程(中英词表并列)
    if normalized in _CONTEXT_DEPENDENT_EXACT or normalized in _CONTEXT_DEPENDENT_EXACT_EN:
        return QUERY_TYPE_COMPLEX
    if any(kw in normalized for kw in _CONTEXT_DEPENDENT_KEYWORDS):
        return QUERY_TYPE_COMPLEX

    # 2.URL/文件格式硬信号: 需要浏览/文件操作
    raw_lower = text.strip().lower()
    if (_URL_PATTERN.search(raw_lower)
            or _FILE_EXT_PATTERN.search(raw_lower)
            or _OFFICE_WORDS_PATTERN.search(raw_lower)):
        return QUERY_TYPE_COMPLEX

    # 3.寒暄
    if (normalized in _CHITCHAT_EXACT or normalized in _CHITCHAT_EXACT_EN
            or _CHITCHAT_PATTERN.match(normalized) or _CHITCHAT_PATTERN_EN.match(raw_lower)):
        return QUERY_TYPE_CHITCHAT

    # 4.通用概念解释/自我介绍(短句)
    if (normalized in _SIMPLE_QA_EXACT or normalized in _SIMPLE_QA_EXACT_EN
            or _SIMPLE_QA_PATTERN.match(normalized)):
        return QUERY_TYPE_SIMPLE_QA

    # 5.执行类动作词(中文子串 + 英文词边界)
    if any(kw in normalized for kw in _COMPLEX_KEYWORDS) or _EN_COMPLEX_PATTERN.search(raw_lower):
        return QUERY_TYPE_COMPLEX

    return None


async def classify_query_with_llm(
        text: str,
        llm: Optional["LLM"] = None,
        has_attachments: bool = False,
) -> str:
    """3层降级分类: 关键词 → LLM → complex

    Layer 1: 关键词快路径 — 高置信度命中直接返回(< 1ms)
    Layer 2: LLM 1-token 分类 — 短消息且关键词未命中时调用(200-500ms)
    Layer 3: complex 降级 — LLM 未传入/超时/失败/长消息时兜底

    Args:
        text: 用户消息文本
        llm: 可选的轻量 LLM 实例(None 时跳过 Layer 2)
        has_attachments: 是否携带附件

    Returns:
        查询类型字符串(chitchat/simple_qa/complex)
    """
    fast = classify_query_type(text, has_attachments=has_attachments)
    if fast is not None:
        return fast

    if llm is None:
        return QUERY_TYPE_COMPLEX

    # 长消息不走 LLM 分类: 无法确定即按复杂任务处理
    if len(_normalize(text)) > _LLM_CLASSIFY_MAX_CHARS:
        return QUERY_TYPE_COMPLEX

    try:
        # 判定提示词按消息语言选择；开关关闭或中文消息沿用中文母版
        language = resolve_working_language(text) if is_reply_language_enabled() else None
        template = pick_localized(_LLM_CLASSIFY_PROMPT_ZH, _LLM_CLASSIFY_PROMPT_EN, language)
        response = await asyncio.wait_for(
            llm.invoke(
                messages=[{"role": "user", "content": template.format(message=text[:500])}],
                tools=None,
                response_format=None,
            ),
            timeout=_LLM_CLASSIFY_TIMEOUT,
        )
        raw = (response.get("content") or "").strip().lower()
        if "chitchat" in raw:
            result = QUERY_TYPE_CHITCHAT
        elif "simple" in raw:
            result = QUERY_TYPE_SIMPLE_QA
        else:
            result = QUERY_TYPE_COMPLEX
        logger.info(f"Query intent LLM classification: text='{text[:50]}', result={result}")
        return result
    except Exception as e:
        logger.debug(f"Query intent LLM classification failed (fallback to complex): {e}")
        return QUERY_TYPE_COMPLEX
