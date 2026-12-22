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

"""技能脚本→沙箱增量同步(领域服务, runner任务路径与沙箱预热池共用)。

背景(0.3.39首响应优化): 预热池沙箱入池时未同步技能脚本, 会话首任务在
启动关键路径全量上传(实测13.5s/60+文件), 用户全程只见"正在准备运行环境"。
共用化后:
- 预热路径: 沙箱入池前后台预同步(_replenish钩子), acquire即就绪
- 任务路径: runner启动时增量校验(md5一致零上传), 作为预同步失败的兜底

增量策略: manifest(相对路径→md5)比对, 仅上传新增/变更文件。
资源来源: 优先统一技能存储的 skill_assets(数据库)经 SkillService.read_asset 读取;
文件仓库作为兼容回退(读取失败或 asset_paths 为空时遍历本地目录)。
"""
import asyncio
import hashlib
import io
import json
import logging
import os
from typing import Dict, List, Optional

from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.sandbox.contract import SANDBOX_WORKDIR, SKILL_MANIFEST_PATH
from app.domain.skills.services.skill_service import SkillService

logger = logging.getLogger(__name__)

# 并行上传文件并发数(防止沙箱httpx连接池过载)
SKILL_SYNC_CONCURRENCY = 5

# 后台补同步任务集合(强引用防GC; done回调自清理, 与沙箱池replenish_tasks同模式)
_background_sync_tasks: set = set()

# 技能伴生资源(BZ轮): 白名单技能除scripts/外需一并同步的运行期伴生资源——
# - assets/    交付模板(如跨境方案plan-template.html; 模板复用替代全文重写,
#   生产281c75f4实证: 模板不在沙箱致LLM从零生成48KB HTML)
# - templates/ rules/ examples/  脚本运行期引用的请求模板/规则库/示例数据
#   (freight_compare经 __file__.parent.parent/rules/ 解析, 沙箱落点天然对齐)
# - config.json 技能根配置(如quote_calculator费率配置)
# 沙箱落点 /home/ubuntu/<技能相对路径>; 注意同子目录同名文件跨技能会互相
# 覆盖, 当前白名单技能内无冲突, 新增技能时需检查
_COMPANION_RESOURCE_DIRS = ("assets", "templates", "rules", "examples")
_COMPANION_RESOURCE_FILES = ("config.json",)
# 沙箱同步范围: 脚本 + 伴生资源
_SYNC_DIRS = ("scripts",) + _COMPANION_RESOURCE_DIRS


def _skill_sync_paths(skill, allowlist: List[str]) -> List[str]:
    """返回技能可同步的相对路径清单(白名单硬闸 + scripts/与伴生资源过滤)

    资源来源优先 skill.asset_paths(统一技能存储); 为空时回退遍历本地目录。
    白名单硬闸(AX轮): 仅 allowlist 内技能进入云沙箱, 第三方未审计脚本/资源
    在同步层即被拦截, 不依赖提示词护栏的软约束。
    伴生资源(BZ轮): assets/templates/rules/examples 与 config.json 与脚本同门禁,
    随脚本落地沙箱, 根治技能脚本运行期缺资源。
    """
    assets = [
        p for p in (getattr(skill, "asset_paths", None) or [])
        if isinstance(p, str) and p
    ]
    syncable = [
        p for p in assets
        if any(p == sub or p.startswith(f"{sub}/") for sub in _SYNC_DIRS)
        or p in _COMPANION_RESOURCE_FILES
    ]
    local_root = getattr(skill, "path", "") or ""
    has_local_syncable = bool(local_root) and (
        any(os.path.isdir(os.path.join(local_root, sub)) for sub in _SYNC_DIRS)
        or any(os.path.isfile(os.path.join(local_root, fname)) for fname in _COMPANION_RESOURCE_FILES)
    )

    if skill.name not in set(allowlist):
        if assets or has_local_syncable:
            logger.warning(
                f"Skill[{skill.name}] has scripts or companion resources but is not in sandbox sync allowlist, not syncing to cloud sandbox"
                "(allow after audit via sandbox_skill_scripts_allowlist in config.yaml)"
            )
        return []

    if syncable:
        return syncable
    if not local_root or not os.path.isdir(local_root):
        return []

    # 文件仓库兼容回退: 未提供asset_paths时遍历本地目录
    paths: List[str] = []
    for sub in _SYNC_DIRS:
        root_dir = os.path.join(local_root, sub)
        if not os.path.isdir(root_dir):
            continue
        for root, _dirs, files in os.walk(root_dir):
            for filename in files:
                local_path = os.path.join(root, filename)
                paths.append(os.path.relpath(local_path, local_root).replace("\\", "/"))
    for fname in _COMPANION_RESOURCE_FILES:
        if os.path.isfile(os.path.join(local_root, fname)):
            paths.append(fname)
    return paths


async def _read_asset_bytes(
        skill_service: SkillService, skill, rel_path: str,
) -> Optional[bytes]:
    """读取技能资源: 统一技能存储(DB)优先, 缺失/异常时回退本地文件仓库"""
    try:
        data = await skill_service.read_asset(skill, rel_path)
        if data is not None:
            return data
    except Exception as e:
        logger.debug(f"Failed to read skill asset, falling back to local file: {skill.name}/{rel_path}, {e}")

    local_root = getattr(skill, "path", "") or ""
    if not local_root:
        return None
    local_path = os.path.join(local_root, rel_path.replace("/", os.sep))
    try:
        with open(local_path, "rb") as f:
            return f.read()
    except Exception:
        return None


async def _build_manifest_from_skills(
        skills, allowlist: List[str], skill_service: SkillService,
) -> Dict[str, str]:
    """构建manifest: {相对路径: md5}(技能白名单过滤, 脚本+伴生资源)

    白名单硬闸(AX轮): 仅allowlist内技能的脚本与伴生资源进入云沙箱——
    第三方未审计脚本/资源在同步层即被拦截, 不依赖提示词护栏的软约束。
    """
    manifest: Dict[str, str] = {}
    for skill in skills:
        for rel_path in _skill_sync_paths(skill, allowlist):
            data = await _read_asset_bytes(skill_service, skill, rel_path)
            if data is None:
                logger.warning(f"Skill resource content missing, skipped: {skill.name}/{rel_path}")
                continue
            manifest[rel_path] = hashlib.md5(data).hexdigest()
    return manifest


async def build_local_skill_manifest(
        skill_service: SkillService, allowlist: List[str],
) -> Dict[str, str]:
    """构建本地技能manifest: {相对路径: md5}(独立入口, 供诊断/测试直调)

    Args:
        skill_service: 技能服务
        allowlist: 白名单
    """
    skills = await skill_service.list_skills()
    return await _build_manifest_from_skills(skills, allowlist, skill_service)


async def read_remote_skill_manifest(sandbox: Sandbox) -> Dict[str, str]:
    """读取沙箱中已有的技能脚本manifest, 读取失败返回空字典(降级全量同步)

    Args:
        sandbox: 沙箱
    """
    try:
        result = await sandbox.read_file(SKILL_MANIFEST_PATH)
        if result.success and result.data:
            content = (result.data or {}).get("content", "")
            if content:
                return json.loads(content)
    except Exception as e:
        logger.debug(f"Failed to read skill manifest, degraded to full sync: {e}")
    return {}


async def write_remote_skill_manifest(sandbox: Sandbox, manifest: Dict[str, str]) -> None:
    """写入技能脚本manifest到沙箱

    Args:
        sandbox: 沙箱
        manifest: 清单数据
    """
    try:
        await sandbox.write_file(
            filepath=SKILL_MANIFEST_PATH,
            content=json.dumps(manifest, ensure_ascii=False),
        )
    except Exception as e:
        logger.warning(f"Failed to write skill manifest: {e}")


async def _upload_skill_file(
        sandbox: Sandbox,
        skill_service: SkillService,
        skill,
        rel_path: str,
        semaphore: asyncio.Semaphore,
) -> None:
    """上传单个技能资源到沙箱(受信号量限流, 失败仅告警不中断整体同步)"""
    data = await _read_asset_bytes(skill_service, skill, rel_path)
    if data is None:
        logger.warning(f"Skill resource content missing, skipping upload: {skill.name}/{rel_path}")
        return
    sandbox_path = f"{SANDBOX_WORKDIR}/{rel_path}"
    async with semaphore:
        try:
            result = await sandbox.upload_file(
                file_data=io.BytesIO(data),
                filepath=sandbox_path,
                filename=os.path.basename(rel_path),
            )
            if not result.success:
                logger.warning(f"Skill resource upload failed: {sandbox_path}, {result.message}")
        except Exception as e:
            logger.warning(f"Skill resource upload error: {sandbox_path}, {e}")


async def sync_skill_scripts(
        sandbox: Sandbox, skill_service: SkillService, allowlist: List[str],
        defer_uploads: bool = False,
) -> None:
    """增量同步技能脚本到沙箱(manifest比对, 无变更零上传)

    defer_uploads=True(任务启动路径): 仅做秒级manifest一致性校验, 有差异时
    转后台任务补同步——全量上传在劣化桥接下可达分钟级, 阻塞会拖死首响应
    (生产会话6822a22e实证: 71文件串行上传6min39s黑洞)。白名单脚本仅在
    文档生成类工具中段使用, 后台数秒完成即赶在实际调用之前。
    defer_uploads=False(预热池路径): 同步完成才入池, 领取即就绪语义不变。

    异常整体吞掉(调用方为任务启动关键路径/预热后台路径, 同步失败
    由运行时工具调用错误自然暴露, 不阻断主流程)。

    Args:
        sandbox: 沙箱
        skill_service: 技能服务
        allowlist: 白名单
        defer_uploads: 是否延迟上传
    """
    try:
        skills = await skill_service.list_skills()
        manifest = await _build_manifest_from_skills(skills, allowlist, skill_service)
        if not manifest:
            logger.debug("No skill scripts to sync")
            return

        remote_manifest = await read_remote_skill_manifest(sandbox)
        changed_files = [
            rel_path for rel_path, md5 in manifest.items()
            if rel_path not in remote_manifest or remote_manifest[rel_path] != md5
        ]
        if not changed_files:
            logger.info(f"Skill scripts need no sync (all {len(manifest)} files up to date)")
            return

        if defer_uploads:
            logger.info(
                f"Skill script differences {len(changed_files)}/{len(manifest)}, switched to background supplementary sync"
                "(task startup path does not block first response)"
            )
            task = asyncio.create_task(
                _upload_changed_scripts(sandbox, skill_service, skills, allowlist, manifest, changed_files)
            )
            _background_sync_tasks.add(task)
            task.add_done_callback(_background_sync_tasks.discard)
            return

        await _upload_changed_scripts(sandbox, skill_service, skills, allowlist, manifest, changed_files)
    except Exception as e:
        logger.warning(f"Skill script incremental sync failed (main flow unaffected): {e}")


async def _upload_changed_scripts(
        sandbox: Sandbox, skill_service: SkillService, skills, allowlist: List[str],
        manifest: Dict[str, str], changed_files: List[str],
) -> None:
    """上传变更脚本并写回manifest(同步/后台补同步共用)"""
    logger.info(f"Skill script upload started: {len(changed_files)} files (concurrency {SKILL_SYNC_CONCURRENCY})")
    # 相对路径→技能映射(同名脚本取首个, 与旧实现线性扫描语义一致)
    owner = {}
    for skill in skills:
        for asset_path in _skill_sync_paths(skill, allowlist):
            owner.setdefault(asset_path, skill)
    semaphore = asyncio.Semaphore(SKILL_SYNC_CONCURRENCY)
    tasks = []
    for rel_path in changed_files:
        skill = owner.get(rel_path)
        if skill is None:
            logger.warning(f"Skill script source missing, skipping upload: {rel_path}")
            continue
        tasks.append(_upload_skill_file(sandbox, skill_service, skill, rel_path, semaphore))
    await asyncio.gather(*tasks)
    logger.info(f"Skill script incremental sync completed: {len(changed_files)}/{len(manifest)} files uploaded")
    await write_remote_skill_manifest(sandbox, manifest)