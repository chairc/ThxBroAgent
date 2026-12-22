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

"""沙箱文件系统契约常量(S3.2 契约治理)

单一定义点: api 侧与沙箱镜像内约定的路径/扩展名/前缀全部收敛于此,
消除散落在 agent_task_runner / planner_react / mcp / shell 等模块的
重复字面量(此前靠注释"对齐"维持一致,存在静默漂移风险)。

修改任何常量前必须同步评估:
1. sandbox 镜像内依赖这些路径的脚本(callback_agent wrapper 等)
2. 已有沙箱容器中的存量文件(manifest/上传目录)
"""
# === 沙箱目录契约 ===
# Agent 工作根目录(交付物默认生成位置,用户主目录)
SANDBOX_WORKDIR = "/home/ubuntu"
# 用户附件上传目录(AgentTaskRunner同步附件的落点)
SANDBOX_UPLOAD_DIR = f"{SANDBOX_WORKDIR}/upload"
# 中间工作区(LLM常用于暂存脚本/中间数据,交付物扫描时过滤)
SANDBOX_WORKSPACE_DIR = f"{SANDBOX_WORKDIR}/workspace"
# 技能脚本manifest存储路径(增量同步的比对基准)
SKILL_MANIFEST_PATH = f"{SANDBOX_WORKDIR}/.skill_manifest.json"
# P11异步任务状态文件目录(生产方:shell async wrapper;消费方:callback_agent)
TASK_STATUS_DIR = "/tmp/task_status"
# P11异步任务 wrapper 脚本沙箱落点(API 写入后 nohup 后台执行)
TASK_WRAPPER_PATH_TEMPLATE = "/tmp/p11_wrapper_{task_id}.py"

# === 交付物契约 ===
# 可交付格式集合(交付链路识别的文件类型, 不再对最终交付格式额外收紧)
# 语义: 允许同步/声明/落库的格式; 过程源码(.py/.js)、日志(.log)与临时文件
# 不在集合内, 仍由代码意图豁免或过程文件过滤兜底。
# md/txt 等文本格式同样是合法最终交付物(用户要求或内容形态需要时直接交付)。
DELIVERABLE_EXTENSIONS = frozenset({
    ".xlsx", ".xls", ".csv",  # 数据表
    ".docx", ".doc", ".pdf",  # 文档
    ".pptx",  # 演示
    ".md", ".markdown", ".txt",  # 文本(仅最终交付物; 过程草稿应放 workspace/)
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg",  # 图表
    ".json", ".xml", ".yaml", ".html", ".htm",  # 结构化数据/网页
    ".zip", ".tar.gz", ".tgz", ".7z",  # 压缩包(多文件工程/批量结果打包交付)
})

# 交付物主动扫描 glob 扩展名(PlannerReAct SUMMARY阶段/Runner步骤增量扫描子集);
# 文本类 .md/.txt 已纳入(它们是合法交付物); workspace/tmp 路径仍由
# INTERMEDIATE_PATH_PREFIXES 过滤, 因此只有根目录的 md/txt 会被识别为交付物。
DELIVERABLE_SCAN_EXTENSIONS = (
    ".xlsx", ".xls", ".csv",                    # 数据表
    ".docx", ".doc", ".pdf", ".pptx",           # 文档/演示
    ".md", ".markdown", ".txt",                 # 非正式文本
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg",  # 图片
    ".html",                                    # 网页报告
    ".zip", ".tar.gz", ".tgz", ".7z",           # 压缩包(打包交付)
)

# 最终交付格式白名单 = 可交付格式集合(不再单独收紧, md/txt 可作为最终交付物)
# 保留该名称供既有调用点使用; 源码/日志/临时文件仍不在集合内,
# 源码类交付由 CODE_DELIVERY_INTENT_KEYWORDS 意图豁免放行。
FINAL_DELIVERY_EXTENSIONS = DELIVERABLE_EXTENSIONS

# 源码/技术产物交付意图关键词(编程与可视化任务的格式豁免信号)
# 语义: 用户消息命中任一关键词时,任务本身要求的源码/技术格式文件
# (.py/.sql/.mmd/.md源文件等)是合法最终交付物,尊重LLM显式声明交付。
# 设计动机: 格式白名单是"办公场景导向",会误伤编程任务(.py是交付物)
# 与mermaid可视化任务(输出为内嵌mermaid的.md)——交付语义应由任务意图决定。
CODE_DELIVERY_INTENT_KEYWORDS = (
    # 编程类
    "代码", "编程", "脚本", "函数", "爬虫", "程序", "算法", "源码", "开发",
    "python", "java", "javascript", "typescript", "sql", "api", "sdk", "excel宏",
    # 可视化类(mermaid等图表源文件交付)
    "流程图", "架构", "思维导图", "时序图", "状态图", "关系图", "拓扑图",
    "可视化", "mermaid", "图表", "erd图", "uml", "对比图", "泳道图",
)


def normalize_delivery_extension(path: object) -> str:
    """提取并归一化交付格式扩展名

    Args:
        path: 文件路径或名称

    Returns:
        str: 小写扩展名；.tar.gz 按双段保留，无扩展名返回空串
    """
    if not isinstance(path, str) or not path or "." not in path:
        return ""
    ext = "." + path.rsplit(".", 1)[-1].lower()
    if ext == ".gz" and path.lower().endswith(".tar.gz"):
        return ".tar.gz"
    return ext


def is_final_delivery_path(path: object) -> bool:
    """判断路径是否属于最终交付格式白名单

    Args:
        path: 文件路径

    Returns:
        bool: 允许交付返回 True
    """
    return normalize_delivery_extension(path) in FINAL_DELIVERY_EXTENSIONS


def is_sandbox_internal_path(path: object) -> bool:
    """判断路径是否属于沙箱内部文件系统

    Args:
        path: 文件路径

    Returns:
        bool: 沙箱内部路径返回 True；UNC/HTTP 等外部路径返回 False
    """
    if not isinstance(path, str) or not path.strip():
        return False
    normalized = path.strip()
    if normalized.startswith("//") or normalized.startswith("http://") or normalized.startswith("https://"):
        return False
    return True


def has_code_delivery_intent(text: object) -> bool:
    """判断用户消息是否表达源码或可视化交付意图

    Args:
        text: 用户消息文本

    Returns:
        bool: 命中关键词返回 True
    """
    if not isinstance(text, str) or not text:
        return False
    text_lower = text.lower()
    return any(kw in text_lower for kw in CODE_DELIVERY_INTENT_KEYWORDS)


# 交付物扫描 glob 模式(单一定义点: Runner步骤增量扫描与PlannerReAct SUMMARY扫描共享)
DELIVERABLE_SCAN_GLOB_PATTERNS = tuple(
    f"*{ext}" for ext in DELIVERABLE_SCAN_EXTENSIONS
)


def upgrade_delivery_semantics(
    source: str, is_final: bool, incoming_source: str, incoming_is_final: bool,
) -> tuple:
    """P5交付语义升级规则(单一定义点): 语义只强不弱

    - attachment覆盖scan/skill: LLM显式attachments声明的权威性高于扫描发现
    - is_final只升不降: 一旦视为最终交付物不回退为过程文件

    Runner内存态(_known_sync_files)与Worker队列态(enqueue合并)共用本规则,
    防止双端各写一份导致判定漂移。

    Returns:
        (merged_source, merged_is_final) 升级后的语义二元组
    """
    merged_source = "attachment" if incoming_source == "attachment" else source
    return merged_source, is_final or incoming_is_final


# 中间产物路径前缀(不同步到交付物列表,交付物扫描时过滤)
INTERMEDIATE_PATH_PREFIXES = (
    "/tmp/",
    f"{SANDBOX_WORKSPACE_DIR}/",
    f"{SANDBOX_WORKDIR}/.skill",
)

# === 路径识别契约 ===
# MCP参数值中视为"沙箱文件路径"的前缀(命中则自动下载并上传至MCP服务端)
SANDBOX_PATH_PREFIXES = (f"{SANDBOX_WORKDIR}/", "/tmp/", "/root/")


def is_sandbox_path(value: object) -> bool:
    """判断值是否为沙箱内文件路径

    Args:
        value: 候选参数值

    Returns:
        bool: 命中沙箱路径前缀返回 True
    """
    return isinstance(value, str) and any(
        value.startswith(prefix) for prefix in SANDBOX_PATH_PREFIXES
    )


def is_user_upload_path(path: object) -> bool:
    """判断路径是否为用户上传原件

    Args:
        path: 文件路径

    Returns:
        bool: 位于用户上传目录时返回 True
    """
    if not isinstance(path, str) or not path:
        return False
    return path == SANDBOX_UPLOAD_DIR or path.startswith(f"{SANDBOX_UPLOAD_DIR}/")
