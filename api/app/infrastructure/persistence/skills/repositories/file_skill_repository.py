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

"""SKILL.md 元数据解析与依赖门控辅助函数

数据库技能仓储(`db_skill_repository.py`)与迁移脚本复用本模块的解析函数,
从 SKILL.md frontmatter 提取 dependency/metadata/requires 并做依赖门控判断。
运行时以数据库为唯一事实来源, 不再提供文件系统仓储实现。
"""
import os
import shutil
from typing import Optional, Tuple

from app.domain.skills.models.skill import SkillDependency, SkillMetadata, SkillRequires


# ── 模块级解析与门控函数 ──────────────────────────────────

def _parse_dependency(dep_data) -> Optional[SkillDependency]:
    """解析dependency字段（Python/系统包依赖声明）"""
    if not dep_data or not isinstance(dep_data, dict):
        return None
    return SkillDependency(
        python=dep_data.get("python", []),
        system=dep_data.get("system", []),
    )


def _parse_metadata(meta_data) -> Optional[SkillMetadata]:
    """解析metadata兼容块"""
    if not meta_data or not isinstance(meta_data, dict):
        return None
    return SkillMetadata(
        version=meta_data.get("version"),
        category=meta_data.get("category"),
        sources=meta_data.get("sources"),
    )


def _parse_requires(frontmatter: dict) -> Optional[SkillRequires]:
    """解析requires字段，兼容两种声明格式:
    1. 顶层requires字段: requires: {bins: [...], env: [...]}
    2. metadata.openclaw.requires: metadata: {"openclaw": {"requires": {"bins": [...]}}}
    """
    requires_data = frontmatter.get("requires")
    if not requires_data or not isinstance(requires_data, dict):
        requires_data = _extract_requires_from_metadata(frontmatter.get("metadata"))
    if not requires_data:
        return None
    return SkillRequires(
        bins=requires_data.get("bins", []),
        any_bins=requires_data.get("anyBins", requires_data.get("any_bins", [])),
        env=requires_data.get("env", []),
    )


def _extract_requires_from_metadata(meta_data) -> Optional[dict]:
    """从metadata.openclaw.requires中提取依赖声明（兼容OpenClaw格式）"""
    if not meta_data or not isinstance(meta_data, dict):
        return None
    openclaw = meta_data.get("openclaw")
    if not openclaw or not isinstance(openclaw, dict):
        return None
    requires = openclaw.get("requires")
    if requires and isinstance(requires, dict):
        return requires
    return None


def _check_requires(requires: SkillRequires) -> Tuple[str, str]:
    """检查依赖门控条件, 返回(bin提示, env禁用原因)

    C4语义拆分: bins/any_bins在API容器检测与执行环境脱节→仅提示;
    env属API进程语义(密钥/开关)→不满足时禁用。
    """
    bin_reasons = []
    env_reasons = []

    if requires.bins:
        missing = [b for b in requires.bins if not shutil.which(b)]
        if missing:
            bin_reasons.append(f"缺少命令: {', '.join(missing)}")

    if requires.any_bins:
        if not any(shutil.which(b) for b in requires.any_bins):
            bin_reasons.append(f"缺少任一命令: {', '.join(requires.any_bins)}")

    if requires.env:
        missing_env = [e for e in requires.env if not os.environ.get(e)]
        if missing_env:
            env_reasons.append(f"缺少环境变量: {', '.join(missing_env)}")

    return "; ".join(bin_reasons), "; ".join(env_reasons)
