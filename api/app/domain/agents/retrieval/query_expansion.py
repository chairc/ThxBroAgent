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

"""检索语义化L1: 查询侧同义词/别名词典扩展(C3)

设计要点:
- 纯本地词典匹配, 零LLM成本零外部依赖; 组激活条件为"查询token与组内
  任一同义词的token集有交集"(CJK bigram子串语义), 激活后整组同义token
  并入FTS OR串提升中文口语化查询的召回
- 三线共用(知识库/记忆/会话召回/技能匹配); 输出token已过cjk_tokenizer
  同款白名单消毒(保证to_tsquery无注入面)并去重
- 词典内置办公通用包, 管理员可经AgentConfig.query_expansion_groups追加
  领域包(OC1决策: 内置+可配置扩展, 配置文件即事实源)
"""
from typing import Dict, List, Optional, Set

from app.domain.knowledge.text.cjk_tokenizer import tokenize

# 扩展token总数上限(与检索服务_MAX_QUERY_TOKENS同量级, 防OR串爆长)
_MAX_EXPANSION_TOKENS = 24

# 内置同义词组(组名→同义词列表; 组内任一词命中即激活整组)
# 收录原则: 办公高频且语义等价, 刻意排除过泛词(如"文件/内容")防召回噪音
_DEFAULT_SYNONYM_GROUPS: Dict[str, List[str]] = {
    # 文档场景
    "invitation": ["邀请函", "请柬", "邀请信", "invite", "invitation"],
    "minutes": ["会议纪要", "会议记录", "minutes"],
    "weekly_report": ["周报", "工作周报", "weekly report"],
    "contract": ["合同", "协议书", "contract", "agreement"],
    "resume": ["简历", "履历", "resume", "cv"],
    "invoice": ["发票", "票据", "invoice", "receipt"],
    "manual": ["说明书", "用户手册", "使用指南", "manual", "guide"],
    "proposal": ["方案", "计划书", "proposal", "plan"],
    "summary": ["总结", "汇报", "summary", "report"],
    # 办公格式
    "spreadsheet": ["excel", "表格", "xlsx", "工作表", "spreadsheet"],
    "document": ["word", "docx", "报告文档", "word文档"],
    "slides": ["ppt", "pptx", "演示文稿", "幻灯片", "slides"],
    "archive": ["压缩包", "zip", "rar", "归档", "archive"],
    # 系统应用
    "browser": ["浏览器", "chrome", "谷歌浏览器", "edge", "firefox", "browser"],
    "wechat": ["微信", "企业微信", "wechat", "wxwork"],
    "email": ["邮件", "邮箱", "email", "mail"],
    "terminal": ["终端", "命令行", "cmd", "powershell", "shell", "terminal"],
    "explorer": ["文件管理器", "资源管理器", "explorer", "文件浏览器"],
    "notepad": ["记事本", "notepad", "文本编辑器"],
    "calculator": ["计算器", "calculator"],
    # 通用动作/对象
    "screenshot": ["截图", "屏幕截图", "screenshot", "截屏"],
    "download": ["下载", "downloads", "下载目录"],
    "desktop": ["桌面", "desktop", "桌面目录"],
    "image": ["图片", "照片", "image", "photo", "jpg", "png"],
    "video": ["视频", "video", "mp4", "影片"],
    "audio": ["音频", "音乐", "audio", "mp3"],
    "backup": ["备份", "backup", "备份文件"],
    "password": ["密码", "口令", "password"],
    "login": ["登录", "登陆", "login", "sign in"],
}


def expand_query_terms(
        query: str,
        extra_groups: Optional[Dict[str, List[str]]] = None,
) -> List[str]:
    """L1查询扩展(token版): 返回可并入FTS OR串的同义token(不含查询原token)

    Args:
        query: 原始查询文本
        extra_groups: 管理员追加的同义词组(与内置组合并, 同名覆盖)

    Returns:
        扩展token列表(去重/消毒/保序, 上限_MAX_EXPANSION_TOKENS);
        无激活组时返回空列表(检索行为与既有完全一致)
    """
    expanded: List[str] = []
    seen: Set[str] = set(tokenize(query))
    for terms in _activated_groups(query, extra_groups):
        for term in terms:
            for token in tokenize(term):
                if token not in seen:
                    seen.add(token)
                    expanded.append(token)
                    if len(expanded) >= _MAX_EXPANSION_TOKENS:
                        return expanded
    return expanded


def expand_query_words(
        query: str,
        extra_groups: Optional[Dict[str, List[str]]] = None,
) -> List[str]:
    """L1查询扩展(原词版): 返回激活组的同义原词(供包含匹配类调用方如SkillMatcher)

    与token版共用激活判定; 返回原词(非bigram碎片), 去重保序无上限(组词量天然有限)

    Args:
        query: 查询文本
        extra_groups: 额外群组
    """
    words: List[str] = []
    query_lower = str(query).lower()
    for terms in _activated_groups(query, extra_groups):
        for term in terms:
            normalized = str(term).strip().lower()
            if normalized and normalized not in query_lower and normalized not in words:
                words.append(normalized)
    return words


def _activated_groups(
        query: str,
        extra_groups: Optional[Dict[str, List[str]]],
) -> List[List[str]]:
    """返回被查询激活的同义词组(组内任一词与查询token有交集即激活)"""
    query_tokens: Set[str] = set(tokenize(query))
    if not query_tokens:
        return []

    groups: Dict[str, List[str]] = dict(_DEFAULT_SYNONYM_GROUPS)
    if extra_groups:
        groups.update({
            str(name).lower(): [str(term) for term in terms]
            for name, terms in extra_groups.items()
        })

    activated: List[List[str]] = []
    for terms in groups.values():
        for term in terms:
            term_tokens = tokenize(term)
            if term_tokens and query_tokens.intersection(term_tokens):
                activated.append(terms)
                break
    return activated