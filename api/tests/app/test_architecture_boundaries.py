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

"""分层依赖方向门禁。

扫描 `app/domain` 下全部 Python 文件的 import 节点（含函数内延迟导入与
`TYPE_CHECKING` 分支），确保领域层不反向依赖 `application` / `infrastructure`
/ `interfaces`；同时扫描 `app/infrastructure`，确保基础设施层不依赖
`application` / `interfaces`；扫描 `app/interfaces`，确保接口层不直接导入
`infrastructure`（应经 `application` 服务或 `bootstrap/wiring` 装配入口）；
扫描 `app/core`，确保核心层不依赖外三层，领域层仅允许经 `domain.ports` 访问端口。
既有的临时妥协登记在 `_ALLOWED_VIOLATIONS`，每项必须写明原因与计划移除批次；
清理完成后对应条目必须删除，否则本门禁同样失败。
"""
import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_API_ROOT = Path(__file__).resolve().parents[2]
_DOMAIN_ROOT = _API_ROOT / "app" / "domain"
_INFRASTRUCTURE_ROOT = _API_ROOT / "app" / "infrastructure"
_INTERFACES_ROOT = _API_ROOT / "app" / "interfaces"
_CORE_ROOT = _API_ROOT / "app" / "core"

# 领域层禁止导入的外层包前缀
_FORBIDDEN_PREFIXES = (
    "app.application",
    "app.infrastructure",
    "app.interfaces",
)

# 基础设施层只能向内依赖 domain / core，禁止触碰应用层与接口层
_INFRASTRUCTURE_FORBIDDEN_PREFIXES = (
    "app.application",
    "app.interfaces",
)

# 接口层禁止直接导入基础设施（具体实现由 bootstrap/wiring 装配后注入）
_INTERFACES_FORBIDDEN_PREFIXES = (
    "app.infrastructure",
)

# 核心层禁止依赖外三层；领域层只允许引用 domain.ports 端口
_CORE_FORBIDDEN_PREFIXES = (
    "app.application",
    "app.interfaces",
    "app.infrastructure",
)


@dataclass(frozen=True)
class _Allowance:
    """白名单条目

    Attributes:
        reason: 允许存在的具体原因
        batch: 计划移除的任务批次
    """

    reason: str
    batch: str


# 键为 (相对 app/domain 的路径, 命中的禁止前缀)
# 202611 外依赖收敛已全部清理；后续如确需临时豁免，必须写明原因与移除批次
_ALLOWED_VIOLATIONS: Dict[Tuple[str, str], _Allowance] = {}


def _match_prefix(module: str, prefixes: Tuple[str, ...] = _FORBIDDEN_PREFIXES) -> Optional[str]:
    """判断模块名是否命中禁止前缀

    Args:
        module: 完整模块名
        prefixes: 禁止前缀集合

    Returns:
        命中的禁止前缀；未命中返回 None
    """
    for prefix in prefixes:
        if module == prefix or module.startswith(f"{prefix}."):
            return prefix
    return None


def _iter_imported_modules(tree: ast.AST) -> List[Tuple[str, int]]:
    """提取语法树中的全部被导入模块名

    Args:
        tree: 已解析的语法树

    Returns:
        (模块名, 行号) 列表；相对导入不参与判断
    """
    imported: List[Tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level or not node.module:
                continue
            imported.append((node.module, node.lineno))
            # 兼容 `from app import infrastructure` 形式
            imported.extend(
                (f"{node.module}.{alias.name}", node.lineno)
                for alias in node.names
            )
    return imported


def collect_violations(
        root: Path,
        prefixes: Tuple[str, ...] = _FORBIDDEN_PREFIXES,
) -> Dict[Tuple[str, str], List[int]]:
    """收集指定层对外层的导入违规

    Args:
        root: 待扫描层根目录
        prefixes: 禁止导入的包前缀

    Returns:
        (相对路径, 禁止前缀) → 行号列表
    """
    violations: Dict[Tuple[str, str], List[int]] = {}
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        # 个别历史文件带 BOM，utf-8-sig 可在解析时剥离
        tree = ast.parse(
            path.read_text(encoding="utf-8-sig"),
            filename=str(path),
        )
        for module, lineno in _iter_imported_modules(tree):
            prefix = _match_prefix(module, prefixes)
            if prefix is None:
                continue
            lines = violations.setdefault((relative, prefix), [])
            if lineno not in lines:
                lines.append(lineno)
    return violations


def test_domain_imports_do_not_reach_outer_layers() -> None:
    """领域层不得新增对外层依赖，也不得保留已失效的白名单条目"""
    violations = collect_violations(_DOMAIN_ROOT)
    actual = set(violations)
    allowed = set(_ALLOWED_VIOLATIONS)

    unexpected = sorted(actual - allowed)
    stale = sorted(allowed - actual)

    assert not unexpected, (
        "领域层新增了对外层依赖（domain 只能依赖 domain 与 app.core）:\n"
        + "\n".join(
            f"  {path}: {prefix} (line {violations[(path, prefix)]})"
            for path, prefix in unexpected
        )
    )
    assert not stale, (
        "白名单条目已不再命中，必须从 _ALLOWED_VIOLATIONS 删除:\n"
        + "\n".join(f"  {path}: {prefix}" for path, prefix in stale)
    )


def test_infrastructure_imports_do_not_reach_application_or_interfaces() -> None:
    """基础设施层只能向内依赖 domain / core，不得触碰应用层与接口层"""
    violations = collect_violations(
        _INFRASTRUCTURE_ROOT,
        _INFRASTRUCTURE_FORBIDDEN_PREFIXES,
    )

    assert not violations, (
        "基础设施层新增了对 application / interfaces 的依赖:\n"
        + "\n".join(
            f"  {path}: {prefix} (line {lines})"
            for (path, prefix), lines in sorted(violations.items())
        )
    )


def test_interfaces_do_not_import_infrastructure() -> None:
    """接口层不得直接导入基础设施，应经 application 服务或 bootstrap/wiring 装配

    扫描覆盖函数内延迟导入与 TYPE_CHECKING 分支。
    """
    violations = collect_violations(
        _INTERFACES_ROOT,
        _INTERFACES_FORBIDDEN_PREFIXES,
    )

    assert not violations, (
        "接口层新增了对 infrastructure 的直接依赖（改经 application 服务或 "
        "bootstrap/wiring 装配入口）:\n"
        + "\n".join(
            f"  {path}: {prefix} (line {lines})"
            for (path, prefix), lines in sorted(violations.items())
        )
    )


def collect_core_violations(root: Path) -> Dict[Tuple[str, str], List[int]]:
    """收集核心层对外三层及非端口领域模块的依赖违规

    Args:
        root: 待扫描的 core 根目录

    Returns:
        (相对路径, 禁止前缀) → 行号列表
    """
    violations = collect_violations(root, _CORE_FORBIDDEN_PREFIXES)
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        tree = ast.parse(
            path.read_text(encoding="utf-8-sig"),
            filename=str(path),
        )
        for module, lineno in _iter_imported_modules(tree):
            if module != "app.domain" and not module.startswith("app.domain."):
                continue
            if module == "app.domain.ports" or module.startswith("app.domain.ports."):
                continue
            lines = violations.setdefault((relative, "app.domain (non-port)"), [])
            if lineno not in lines:
                lines.append(lineno)
    return violations


def test_core_only_uses_domain_ports_and_no_outer_layers() -> None:
    """核心层不得依赖外三层，领域层仅允许引用 domain.ports 运行期端口"""
    violations = collect_core_violations(_CORE_ROOT)

    assert not violations, (
        "核心层新增了对外三层或非端口领域模块的依赖（运行期能力请经 domain.ports 端口）:\n"
        + "\n".join(
            f"  {path}: {prefix} (line {lines})"
            for (path, prefix), lines in sorted(violations.items())
        )
    )


def test_allowlist_entries_document_reason_and_batch() -> None:
    """白名单必须写明原因与移除批次，避免成为永久豁免"""
    for key, allowance in _ALLOWED_VIOLATIONS.items():
        assert allowance.reason.strip(), f"{key} 缺少原因"
        assert allowance.batch.strip(), f"{key} 缺少移除批次"


def test_scanner_catches_delayed_and_type_checking_imports(tmp_path: Path) -> None:
    """扫描器必须覆盖函数内延迟导入与 TYPE_CHECKING 分支"""
    sample = tmp_path / "sample.py"
    sample.write_text(
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from app.application.demo import Service\n"
        "def run() -> None:\n"
        "    from app.infrastructure.storage.redis import get_redis\n"
        "    from app import interfaces\n"
        "    from app.domain.agents.core.agent_base import BaseAgent\n",
        encoding="utf-8",
    )

    violations = collect_violations(tmp_path)

    assert violations[("sample.py", "app.application")] == [3]
    assert violations[("sample.py", "app.infrastructure")] == [5]
    assert violations[("sample.py", "app.interfaces")] == [6]

    interface_violations = collect_violations(tmp_path, _INTERFACES_FORBIDDEN_PREFIXES)

    assert interface_violations[("sample.py", "app.infrastructure")] == [5]

    core_violations = collect_core_violations(tmp_path)

    assert core_violations[("sample.py", "app.infrastructure")] == [5]
    assert core_violations[("sample.py", "app.application")] == [3]
    assert core_violations[("sample.py", "app.domain (non-port)")] == [7]
