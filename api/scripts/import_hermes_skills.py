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

"""Hermes技能包导入脚本(M3, 方案§5.4/R6): 将hermes-agent内置技能中通用子集
转译为本项目系统级文件技能(api/skills/<name>/SKILL.md)

过滤策略(R6, 只导入导入后可用的子集):
- 依赖过滤: 正文引用hermes专属工具(pm_/skills_hub/delegate_/memory_等)即跳过
- 平台过滤: frontmatter.platforms与云沙箱(Linux)/本地节点(Windows)无交集即跳过
- 正文工具名映射: execute_command→shell_execute(裸词terminal等普通词汇不动)

用法(api目录): python scripts/import_hermes_skills.py [--dry-run]
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

# 自举项目根路径以复用E1技能规范(单一事实来源)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.domain.skills.skill_spec import SKILL_DESCRIPTION_MAX_LENGTH

HERMES_SKILLS_DIR = Path(r"E:\workProjs\hermes-agent\skills")
TARGET_SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"

# hermes技能为分类二级目录(skills/<category>/<name>/SKILL.md), 需递归扫描;
# index-cache为运行期缓存目录非技能源, 排除
_EXCLUDED_DIRS = {"index-cache"}

# hermes专属工具依赖(出现即跳过: 本项目无对应能力, 导入后不可用)
_HERMES_ONLY_TOOLS = re.compile(
    r"\b(pm_|skills_hub|skill_manage|delegate_|memory_|code_execution_rpc|"
    r"hermes_|tui_|gateway_)\w*",
    re.IGNORECASE,
)

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

# 正文工具名映射(R6): 仅替换无歧义的完整工具名; 裸词terminal等普通词汇不动
_TOOL_NAME_REMAP = {"execute_command": "shell_execute"}


def _remap_tool_names(body: str) -> str:
    for hermes_name, our_name in _TOOL_NAME_REMAP.items():
        body = re.sub(rf"\b{hermes_name}\b", our_name, body)
    return body


# 运行平台白名单: 云沙箱(Linux)+本地节点(Windows); 与之无交集的技能(如仅macos)跳过
_SUPPORTED_PLATFORMS = {"windows", "linux"}


def _supports_supported_platform(raw: str) -> bool:
    """解析platforms字段(如[macos]/[macos, linux]), 与支持平台有交集才可用"""
    platforms = {p.strip().lower() for p in raw.strip("[]").split(",") if p.strip()}
    return bool(platforms & _SUPPORTED_PLATFORMS) if platforms else True


def parse_skill(md_path: Path):
    text = md_path.read_text(encoding="utf-8")
    matched = FRONTMATTER_RE.match(text)
    if not matched:
        return None
    frontmatter, body = matched.group(1), text[matched.end():]
    meta = {}
    for line in frontmatter.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return meta, body


def main() -> None:
    parser = argparse.ArgumentParser(description="导入Hermes通用技能子集")
    parser.add_argument("--dry-run", action="store_true", help="仅列出候选不写入")
    args = parser.parse_args()

    if not HERMES_SKILLS_DIR.exists():
        sys.exit(f"Hermes技能目录不存在: {HERMES_SKILLS_DIR}")

    imported, skipped = [], []
    for skill_md in sorted(HERMES_SKILLS_DIR.rglob("SKILL.md")):
        if _EXCLUDED_DIRS & set(skill_md.parts):
            continue
        parsed = parse_skill(skill_md)
        if parsed is None:
            skipped.append((skill_md.parent.name, "无frontmatter"))
            continue
        meta, body = parsed
        name = meta.get("name", skill_md.parent.name)
        description = meta.get("description", "")
        # 依赖过滤: hermes专属工具/缺失描述的跳过(R6仅导入可用子集)
        if not description:
            skipped.append((name, "缺description"))
            continue
        if not _supports_supported_platform(meta.get("platforms", "")):
            skipped.append((name, f"平台不适用({meta.get('platforms', '')})"))
            continue
        if _HERMES_ONLY_TOOLS.search(body):
            skipped.append((name, "依赖hermes专属工具"))
            continue
        target_dir = TARGET_SKILLS_DIR / name
        if target_dir.exists():
            skipped.append((name, "已存在"))
            continue
        imported.append(name)
        if not args.dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)
            # 重写SKILL.md: 规范frontmatter(双引号防YAML特殊字符)+原正文
            safe_description = description[:SKILL_DESCRIPTION_MAX].replace('"', "'")
            (target_dir / "SKILL.md").write_text(
                f'---\nname: {name}\ndescription: "{safe_description}"\nenabled: true\n---\n\n{_remap_tool_names(body)}',
                encoding="utf-8",
            )
            # 脚本资源随目录整体复制(若有)
            for extra in skill_md.parent.iterdir():
                if extra.name != "SKILL.md" and extra.is_file():
                    shutil.copy2(extra, target_dir / extra.name)

    print(f"导入 {len(imported)} 个: {', '.join(imported) or '(无)'}")
    print(f"跳过 {len(skipped)} 个:")
    for name, reason in skipped:
        print(f"  - {name}: {reason}")
    if not args.dry_run:
        print(f"目标目录: {TARGET_SKILLS_DIR}(重启api或调用refresh热加载生效)")


if __name__ == "__main__":
    main()
