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

"""技能包解析与安全校验(上传/迁移共用)

职责:
- 解析 SKILL.md frontmatter 与正文
- 组装/回写完整 SKILL.md
- 校验资源路径(路径穿越/重复/超限/可执行内容)
- 产出供前端预览的解析结果(不含数据库写入)

安全红线:
- 上传仅保存与审核, 不执行脚本
- 仅允许文本类脚本/模板/参考资料; 二进制与可执行文件拒绝
"""
import base64
import hashlib
import mimetypes
import re
from typing import Dict, Iterable, List, Optional, Tuple

import yaml

from app.domain.skills.models.skill_catalog import SkillAssetMeta, SkillPackageParseResult
from app.domain.skills.authoring.spec_validator import validate_skill_spec

_YAML_FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---[^\S\n]*\n", re.DOTALL)

MAX_ASSET_FILES = 200
MAX_ASSET_BYTES = 2 * 1024 * 1024          # 单文件 2MB
MAX_TOTAL_ASSET_BYTES = 20 * 1024 * 1024   # 合计 20MB

# 允许的资源目录前缀(技能包结构约定)
ALLOWED_ASSET_PREFIXES = ("scripts/", "references/", "assets/", "templates/", "examples/")

# 明确拒绝的可执行/二进制扩展名(脚本源码如 .py/.sh/.js 允许, 但永不自动执行)
FORBIDDEN_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bin", ".msi", ".com", ".scr",
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar",
    ".jar", ".war", ".class", ".pyc", ".pyd", ".o", ".a",
}

TEXT_EXTENSIONS = {
    ".md", ".txt", ".py", ".js", ".ts", ".tsx", ".jsx", ".sh", ".bash",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".csv",
    ".html", ".htm", ".css", ".scss", ".xml", ".sql", ".rb", ".go", ".java",
    ".c", ".h", ".cpp", ".hpp", ".j2", ".jinja", ".tmpl", ".mustache",
    ".env", ".gitignore", ".dockerfile", ".sample", ".example",
}


def sha256_hex(data: bytes) -> str:
    """计算 SHA256 十六进制摘要

    Args:
        data: 数据
    """
    return hashlib.sha256(data).hexdigest()


def as_str_list(value) -> List[str]:
    """把 frontmatter 字段规范为字符串列表(兼容逗号分隔字符串)

    Args:
        value: 取值
    """
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def parse_skill_markdown(markdown: str) -> Tuple[Dict, str]:
    """解析完整 SKILL.md, 返回(frontmatter, body); 无frontmatter时元数据为空

    Args:
        markdown: Markdown
    """
    if not markdown:
        return {}, ""
    match = _YAML_FRONTMATTER_PATTERN.match(markdown)
    if not match:
        return {}, markdown.strip()
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return {}, markdown.strip()
    if not isinstance(meta, dict):
        return {}, markdown.strip()
    return meta, markdown[match.end():].strip()


def compose_skill_markdown(name: str, description: str, body: str, extra: Optional[Dict] = None) -> str:
    """由名称/描述/正文组装完整 SKILL.md(frontmatter使用YAML安全序列化)

    Args:
        name: 名称
        description: 描述
        body: 请求体
        extra: 附加参数
    """
    frontmatter: Dict = {
        "name": name,
        "description": description,
    }
    for key, value in (extra or {}).items():
        if value is not None:
            frontmatter[key] = value
    yaml_text = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False, default_flow_style=False).strip()
    return f"---\n{yaml_text}\n---\n\n{(body or '').strip()}\n"


def normalize_relative_path(raw: str) -> str:
    """规范化资源相对路径(统一/分隔, 去前导./)

    Args:
        raw: 原始数据
    """
    path = (raw or "").replace("\\", "/").strip()
    while path.startswith("./"):
        path = path[2:]
    return path


def validate_asset_path(relative_path: str) -> Optional[str]:
    """校验单个资源路径, 返回错误信息(合法返回None)

    Args:
        relative_path: 相对路径
    """
    path = normalize_relative_path(relative_path)
    if not path:
        return "资源路径为空"
    if path.startswith("/") or re.match(r"^[A-Za-z]:/", path):
        return f"资源路径不允许绝对路径: {relative_path}"
    if ".." in path.split("/"):
        return f"资源路径不允许路径穿越: {relative_path}"
    if path.lower() == "skill.md":
        return "资源路径不能是 SKILL.md"
    if not any(path.startswith(prefix) for prefix in ALLOWED_ASSET_PREFIXES):
        return f"资源路径须位于 {'/'.join(p.rstrip('/') for p in ALLOWED_ASSET_PREFIXES)} 下: {relative_path}"
    ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path.split("/")[-1] else ""
    if ext in FORBIDDEN_EXTENSIONS:
        return f"不允许的可执行/二进制文件类型: {relative_path}"
    if ext and ext not in TEXT_EXTENSIONS:
        return f"不支持的文件类型: {relative_path}"
    return None


def guess_media_type(relative_path: str) -> str:
    """猜测媒体类型

    Args:
        relative_path: 相对路径
    """
    media_type, _ = mimetypes.guess_type(relative_path)
    return media_type or "text/plain"


def decode_asset_bytes(relative_path: str, data: bytes) -> Tuple[Optional[str], str, Optional[str]]:
    """将资源字节转为可入库内容, 返回(content, encoding, error)

    - 文本按utf-8存储
    - 二进制直接拒绝(安全策略: 仅保存文本资源)

    Args:
        relative_path: 相对路径
        data: 数据
    """
    if len(data) > MAX_ASSET_BYTES:
        return None, "text", f"文件超过{MAX_ASSET_BYTES // 1024 // 1024}MB: {relative_path}"
    if b"\x00" in data:
        return None, "text", f"不允许二进制内容: {relative_path}"
    try:
        return data.decode("utf-8"), "text", None
    except UnicodeDecodeError:
        # 非UTF-8文本以base64保存(仍不执行), 避免资源丢失
        return base64.b64encode(data).decode("ascii"), "base64", None


def build_parse_result(
        markdown: str,
        assets: Iterable[Tuple[str, bytes]] = (),
) -> SkillPackageParseResult:
    """解析并校验技能包, 返回 preview 结果(不落库)

    Args:
        markdown: Markdown
        assets: 资产列表
    """
    errors: List[str] = []
    warnings: List[str] = []
    result = SkillPackageParseResult()

    meta, body = parse_skill_markdown(markdown or "")
    if not meta:
        errors.append("SKILL.md 缺少合法的 YAML frontmatter(name/description)")
    name = str(meta.get("name") or "").strip()
    description = str(meta.get("description") or "").strip()
    if not name:
        errors.append("SKILL.md frontmatter 缺少 name")
    if not description:
        errors.append("SKILL.md frontmatter 缺少 description")

    spec = validate_skill_spec(name, description)
    if not spec.is_valid:
        errors.extend(f"规范校验: {issue}" for issue in spec.issues)

    seen = set()
    total_bytes = 0
    asset_metas: List[SkillAssetMeta] = []
    file_count = 0
    for raw_path, data in assets:
        file_count += 1
        path = normalize_relative_path(raw_path)
        path_error = validate_asset_path(path)
        if path_error:
            errors.append(path_error)
            continue
        if path in seen:
            errors.append(f"资源路径重复: {path}")
            continue
        seen.add(path)
        total_bytes += len(data)
        _, encoding, decode_error = decode_asset_bytes(path, data)
        if decode_error:
            errors.append(decode_error)
            continue
        asset_metas.append(SkillAssetMeta(
            relative_path=path,
            media_type=guess_media_type(path),
            content_hash=sha256_hex(data),
            size_bytes=len(data),
        ))
        if encoding == "base64":
            warnings.append(f"非UTF-8文本以base64保存: {path}")
        if path.startswith("scripts/"):
            warnings.append(f"脚本仅保存不自动执行: {path}")

    if file_count > MAX_ASSET_FILES:
        errors.append(f"资源文件数超过上限{MAX_ASSET_FILES}(当前{file_count})")
    if total_bytes > MAX_TOTAL_ASSET_BYTES:
        errors.append(f"资源总大小超过{MAX_TOTAL_ASSET_BYTES // 1024 // 1024}MB")

    result.valid = not errors
    result.name = name
    result.description = description
    result.category = str(meta.get("category") or "")
    result.tags = as_str_list(meta.get("tags"))
    result.keywords = as_str_list(meta.get("keywords"))
    result.file_extensions = as_str_list(meta.get("file_extensions"))
    result.content = markdown or ""
    result.body = body
    result.metadata = meta
    result.assets = asset_metas
    result.errors = errors
    result.warnings = warnings
    return result