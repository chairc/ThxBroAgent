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

"""技能迁移脚本: api/skills(文件) + user_skills(旧表) → 统一技能存储

特性:
- 可重复运行(按 owner+name 幂等, 内容摘要一致则跳过)
- 保留原文件作为回退源, 不删除 api/skills
- 每个技能独立事务, 单条失败不影响其余条目
- 输出可审计报告(数量/内容摘要/资源清单/失败原因与建议)
- --verify 仅校验源与数据库的一致性

用法(api目录):
  python scripts/migrate_skills_to_db.py --dry-run
  python scripts/migrate_skills_to_db.py
  python scripts/migrate_skills_to_db.py --verify
"""
import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text, update  # noqa: E402

from app.domain.skills.models.skill_catalog import SKILL_SCOPE_PERSONAL, SKILL_SCOPE_SYSTEM, SKILL_SOURCE_BUILTIN, SKILL_SOURCE_CONVERSATION, SKILL_SOURCE_USER_CREATED, SKILL_STATUS_PUBLISHED, SkillAsset, SkillRecord, SkillVersion
from app.domain.skills.authoring.package_parser import as_str_list, compose_skill_markdown, decode_asset_bytes, guess_media_type, normalize_relative_path, parse_skill_markdown, sha256_hex, validate_asset_path
from app.infrastructure.persistence.skills.repositories.db_skill_catalog_repository import DBSkillCatalogRepository
from app.infrastructure.storage.postgres import get_postgres, get_session_factory  # noqa: E402

_ASSET_DIRS = ("scripts", "references", "assets", "templates", "examples")
_DEFAULT_REPORT = Path(__file__).resolve().parents[1] / "data" / "skill_import_report.json"


def _read_assets(skill_dir: Path) -> Tuple[List[Tuple[str, bytes]], List[str]]:
    """读取技能目录资源, 返回[(相对路径, 字节)]与错误列表"""
    entries: List[Tuple[str, bytes]] = []
    errors: List[str] = []
    for dirname in _ASSET_DIRS:
        base = skill_dir / dirname
        if not base.is_dir():
            continue
        for root, _dirs, files in os.walk(base):
            for filename in sorted(files):
                local_path = Path(root) / filename
                rel = normalize_relative_path(str(local_path.relative_to(skill_dir)))
                path_error = validate_asset_path(rel)
                if path_error:
                    errors.append(path_error)
                    continue
                try:
                    entries.append((rel, local_path.read_bytes()))
                except OSError as e:
                    errors.append(f"读取失败 {rel}: {e}")
    return entries, errors


def _build_assets(entries: List[Tuple[str, bytes]]) -> Tuple[List[SkillAsset], List[str]]:
    assets: List[SkillAsset] = []
    errors: List[str] = []
    for rel, data in entries:
        content, encoding, error = decode_asset_bytes(rel, data)
        if error:
            errors.append(error)
            continue
        assets.append(SkillAsset(
            id="", skill_id="", version_id="",
            relative_path=rel,
            media_type=guess_media_type(rel),
            content_hash=sha256_hex(data),
            content=content,
            content_encoding=encoding,
            size_bytes=len(data),
        ))
    return assets, errors


async def _upsert_system_skill(
        repo: DBSkillCatalogRepository,
        skill_dir: Path,
        dry_run: bool,
) -> Dict:
    """导入单个系统技能目录, 返回报告条目"""
    name_hint = skill_dir.name
    md_path = skill_dir / "SKILL.md"
    item = {
        "kind": "system", "name": name_hint, "owner_user_id": "",
        "status": "failed", "reason": "", "content_hash": "", "assets": [],
    }
    try:
        markdown = md_path.read_text(encoding="utf-8")
    except OSError as e:
        item["reason"] = f"读取SKILL.md失败: {e}"
        item["suggestion"] = "检查文件权限或编码"
        return item

    meta, body = parse_skill_markdown(markdown)
    name = str(meta.get("name") or name_hint).strip()
    description = str(meta.get("description") or "").strip()
    item["name"] = name
    if not meta:
        item["reason"] = "SKILL.md 缺少合法 frontmatter"
        item["suggestion"] = "补充 name/description 的 YAML frontmatter"
        return item
    if not name or not description:
        item["reason"] = "缺少 name 或 description"
        item["suggestion"] = "按 skill_spec 规范补齐 name/description"
        return item

    entries, asset_errors = _read_assets(skill_dir)
    assets, decode_errors = _build_assets(entries)
    asset_errors.extend(decode_errors)
    if asset_errors:
        # 资源不合法时整条失败(避免静默丢失资源)
        item["reason"] = "; ".join(asset_errors[:5])
        item["suggestion"] = "修正资源路径/类型后重跑; 源文件未改动"
        return item

    digest = sha256_hex(markdown.encode("utf-8"))
    item["content_hash"] = digest
    item["assets"] = [a.relative_path for a in assets]
    item["description"] = description

    existing = await repo.get_by_name(name, owner_user_id="", include_content=True)
    if existing is not None and existing.content_hash == digest:
        db_assets = {a.relative_path: a.content_hash for a in await repo.list_asset_meta(existing.id)}
        src_assets = {a.relative_path: a.content_hash for a in assets}
        if db_assets == src_assets:
            item["status"] = "skipped"
            item["reason"] = "内容摘要与资源清单一致"
            item["skill_id"] = existing.id
            return item

    if dry_run:
        item["status"] = "would_import" if existing is None else "would_update"
        return item

    enabled = bool(meta.get("enabled", True))
    if existing is None:
        record = SkillRecord(
            id="", name=name, description=description,
            category=str(meta.get("category") or ""),
            tags=as_str_list(meta.get("tags")),
            keywords=as_str_list(meta.get("keywords")),
            file_extensions=as_str_list(meta.get("file_extensions")),
            scope=SKILL_SCOPE_SYSTEM,
            source_type=SKILL_SOURCE_BUILTIN,
            status=SKILL_STATUS_PUBLISHED,
            visibility="public",
            owner_user_id="",
            enabled=enabled,
            metadata=meta,
            requires=dict(meta.get("requires") or {}),
            dependency=dict(meta.get("dependency") or {}),
        )
        created = await repo.create_skill(record, SkillVersion(
            id="", skill_id="", version_no=1,
            content=markdown, body=body, metadata=meta,
            content_hash=digest, change_note="系统技能迁移导入", author_user_id="system",
        ), assets=assets)
        item["status"] = "imported"
        item["skill_id"] = created.id
    else:
        await repo.create_version(
            existing.id,
            SkillVersion(
                id="", skill_id=existing.id, version_no=0,
                content=markdown, body=body, metadata=meta,
                content_hash=digest, change_note="系统技能迁移更新", author_user_id="system",
            ),
            assets=assets, change_note="系统技能迁移更新", author_user_id="system",
        )
        await repo.update_skill_fields(
            existing.id,
            description=description,
            category=str(meta.get("category") or ""),
            tags=as_str_list(meta.get("tags")),
            keywords=as_str_list(meta.get("keywords")),
            file_extensions=as_str_list(meta.get("file_extensions")),
            enabled=enabled,
        )
        item["status"] = "updated"
        item["skill_id"] = existing.id
    return item


async def _upsert_user_skill(repo: DBSkillCatalogRepository, row: Dict, dry_run: bool) -> Dict:
    """导入单条旧 user_skills 记录为统一个人技能"""
    row = dict(row)
    name = row.get("name") or ""
    user_id = row.get("user_id") or ""
    description = row.get("description") or ""
    content = row.get("content") or ""
    status = row.get("status") or "enabled"
    source_session_id = row.get("source_session_id") or ""
    row_id = row.get("id") or ""
    item = {
        "kind": "user", "name": name, "owner_user_id": user_id,
        "status": "failed", "reason": "", "content_hash": "", "assets": [],
    }
    raw = compose_skill_markdown(name=name, description=description, body=content)
    digest = sha256_hex(raw.encode("utf-8"))
    item["content_hash"] = digest
    item["description"] = description

    existing = await repo.get_by_name(name, owner_user_id=user_id, include_content=True)
    if existing is not None:
        # 个人技能：已存在即跳过，避免重跑时用旧表内容覆盖迁移后的人工编辑
        item["status"] = "skipped"
        item["reason"] = (
            "已存在且内容摘要一致" if existing.content_hash == digest
            else "已存在(不覆盖迁移后的人工编辑)"
        )
        item["skill_id"] = existing.id
        return item

    if dry_run:
        item["status"] = "would_import"
        return item

    source_type = SKILL_SOURCE_CONVERSATION if source_session_id else SKILL_SOURCE_USER_CREATED
    record = SkillRecord(
        id=row_id, name=name, description=description,
        scope=SKILL_SCOPE_PERSONAL,
        source_type=source_type,
        status=SKILL_STATUS_PUBLISHED,
        visibility="private",
        owner_user_id=user_id,
        enabled=status == "enabled",
        source_session_id=source_session_id,
        metadata={"name": name, "description": description},
    )
    created = await repo.create_skill(record, SkillVersion(
        id="", skill_id=row_id, version_no=1,
        content=raw, body=content, metadata=record.metadata,
        content_hash=digest, change_note="技能迁移初始版本", author_user_id=user_id,
    ), assets=[])
    item["status"] = "imported"
    item["skill_id"] = created.id

    # 个人技能归属用户默认视为已安装(非下载语义)
    await repo.set_state(user_id, item["skill_id"], installed=True, enabled=status == "enabled")
    return item


async def _backfill_usage_skill_ids(session) -> int:
    """把旧 skill_usages 记录按名称+用户回填为稳定 skill_id/version_id

    优先匹配用户个人技能, 回退系统技能; 仅更新 skill_id 为空的旧记录。
    """
    from app.infrastructure.persistence.skills.models.skill_catalog import SkillModel
    from app.infrastructure.persistence.skills.models.skill_usage import SkillUsageModel

    rows = (await session.execute(
        select(SkillModel.name, SkillModel.id, SkillModel.current_version_id, SkillModel.owner_user_id)
        .where(SkillModel.status != "archived")
    )).all()
    system_map = {r.name: (r.id, r.current_version_id) for r in rows if not r.owner_user_id and r.current_version_id}
    user_map = {
        (r.owner_user_id, r.name): (r.id, r.current_version_id)
        for r in rows if r.owner_user_id and r.current_version_id
    }
    usages = (await session.execute(
        select(SkillUsageModel.id, SkillUsageModel.skill_name, SkillUsageModel.user_id)
        .where(SkillUsageModel.skill_id == "")
    )).all()
    updated = 0
    for usage in usages:
        target = user_map.get((usage.user_id or "", usage.skill_name)) or system_map.get(usage.skill_name)
        if not target:
            continue
        await session.execute(
            update(SkillUsageModel)
            .where(SkillUsageModel.id == usage.id)
            .values(skill_id=target[0], version_id=target[1])
        )
        updated += 1
    return updated


async def _verify(repo: DBSkillCatalogRepository, skills_dir: Path) -> List[Dict]:
    """校验源文件与数据库的一致性(数量/摘要/资源清单)"""
    mismatches: List[Dict] = []
    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()):
        markdown = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        meta, _ = parse_skill_markdown(markdown)
        name = str(meta.get("name") or skill_dir.name).strip()
        digest = sha256_hex(markdown.encode("utf-8"))
        record = await repo.get_by_name(name, owner_user_id="", include_content=True)
        if record is None:
            mismatches.append({"name": name, "issue": "数据库不存在"})
            continue
        if record.content_hash != digest:
            mismatches.append({"name": name, "issue": "内容摘要不一致",
                               "source": digest, "db": record.content_hash})
            continue
        entries, _ = _read_assets(skill_dir)
        assets, _ = _build_assets(entries)
        db_assets = {a.relative_path: a.content_hash for a in await repo.list_asset_meta(record.id)}
        src_assets = {a.relative_path: a.content_hash for a in assets}
        if db_assets != src_assets:
            mismatches.append({
                "name": name, "issue": "资源清单/摘要不一致",
                "source_assets": sorted(src_assets), "db_assets": sorted(db_assets),
            })
    return mismatches


async def run(args) -> int:
    skills_dir = Path(args.skills_dir).resolve()
    if not skills_dir.is_dir():
        print(f"技能目录不存在: {skills_dir}", file=sys.stderr)
        return 2

    await get_postgres().init()
    session_factory = get_session_factory()

    async with session_factory() as session:
        repo = DBSkillCatalogRepository(session)
        if args.verify:
            mismatches = await _verify(repo, skills_dir)
            print(json.dumps({"checked_dir": str(skills_dir), "mismatches": mismatches},
                             ensure_ascii=False, indent=2))
            return 1 if mismatches else 0

    report = {
        "generated_at": datetime.now().isoformat(),
        "skills_dir": str(skills_dir),
        "dry_run": bool(args.dry_run),
        "items": [],
    }

    if not args.skip_system:
        for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            if not (skill_dir / "SKILL.md").is_file():
                continue
            async with session_factory() as session:
                item = await _upsert_system_skill(DBSkillCatalogRepository(session), skill_dir, args.dry_run)
                if not args.dry_run and item["status"] in ("imported", "updated"):
                    await session.commit()
                report["items"].append(item)

    if not args.skip_user:
        async with session_factory() as session:
            exists = (await session.execute(
                text("SELECT to_regclass('public.user_skills')")
            )).scalar()
            user_rows = []
            if exists:
                user_rows = (await session.execute(text(
                    "SELECT id, user_id, name, description, content, status, source_session_id "
                    "FROM user_skills"
                ))).mappings().all()
        for row in user_rows:
            async with session_factory() as session:
                item = await _upsert_user_skill(DBSkillCatalogRepository(session), row, args.dry_run)
                if not args.dry_run and item["status"] in ("imported", "updated"):
                    await session.commit()
                report["items"].append(item)

    if not args.dry_run:
        async with session_factory() as session:
            report["usage_backfilled"] = await _backfill_usage_skill_ids(session)
            await session.commit()

    def _count(kind: str, status: str) -> int:
        return sum(1 for i in report["items"] if i["kind"] == kind and i["status"] == status)

    report["summary"] = {
        "system_imported": _count("system", "imported"),
        "system_updated": _count("system", "updated"),
        "system_skipped": _count("system", "skipped"),
        "system_failed": _count("system", "failed"),
        "user_imported": _count("user", "imported"),
        "user_updated": _count("user", "updated"),
        "user_skipped": _count("user", "skipped"),
        "user_failed": _count("user", "failed"),
    }

    # 旧 user_skills 表仅作为迁移源: 全部个人技能迁移成功后可安全删除
    if args.drop_legacy_user_skills and not args.dry_run:
        if args.skip_user:
            report["legacy_user_skills_dropped"] = False
            report["legacy_drop_reason"] = "本次跳过个人技能迁移, 保留原表"
        elif report["summary"]["user_failed"] == 0:
            async with session_factory() as session:
                await session.execute(text("DROP TABLE IF EXISTS user_skills"))
                await session.commit()
            report["legacy_user_skills_dropped"] = True
        else:
            report["legacy_user_skills_dropped"] = False
            report["legacy_drop_reason"] = "存在迁移失败条目, 保留原表以便重跑"

    report_path = Path(args.report).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "summary": report["summary"],
        "report": str(report_path),
        "failed": [
            {k: i.get(k) for k in ("kind", "name", "owner_user_id", "reason", "suggestion")}
            for i in report["items"] if i["status"] == "failed"
        ],
    }, ensure_ascii=False, indent=2))
    has_failed = report["summary"]["system_failed"] > 0 or report["summary"]["user_failed"] > 0
    return 1 if (has_failed and args.fail_on_error) else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="迁移 api/skills 与 user_skills 到统一技能存储")
    parser.add_argument("--skills-dir", default=str(Path(__file__).resolve().parents[1] / "skills"))
    parser.add_argument("--report", default=str(_DEFAULT_REPORT))
    parser.add_argument("--dry-run", action="store_true", help="仅分析不写入")
    parser.add_argument("--verify", action="store_true", help="仅校验源与数据库一致性")
    parser.add_argument("--skip-system", action="store_true")
    parser.add_argument("--skip-user", action="store_true")
    parser.add_argument(
        "--drop-legacy-user-skills", action="store_true",
        help="个人技能全部迁移成功后删除旧 user_skills 表",
    )
    parser.add_argument("--fail-on-error", action="store_true", help="存在失败条目时以非0退出")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
