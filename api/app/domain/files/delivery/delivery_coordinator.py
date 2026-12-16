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

"""7.0巨类拆分(AgentTaskRunner → 协作组件)第一组件: 文件交付链。

承接Runner原散落的交付职责(方法体逐字迁移,行为零变化):
- 沙箱侧同步: 用户附件OSS→沙箱 / 多模态图片直发部件
- 交付决策层: _deliver_file统一入口(P1元数据先行/P5语义升级)
- OSS同步: 写入顺序+大小预检查+重试 / 后台化 / 消息附件并发同步
- 增量扫描: 步骤边界扫描新交付物登记 / SUMMARIZING沙箱扫描兜底
- SSE保护: file工具内容读取分级保护(超大/截断/超时降级)

渐进拆分中间态: 依赖与状态经宿主Runner属性访问(self._r._xxx)——
保持既有测试的patch注入语义(如runner._deliver_file=mock)与行为字节级一致;
7.0收官轮拆LifecycleGuard/SandboxBootstrap后,再将回指收敛为显式依赖注入。
"""
import asyncio
import logging
import os
import re
from typing import BinaryIO, List, Optional, TYPE_CHECKING

from fastapi import UploadFile

from app.domain.ports.sandbox.contract import (
    DELIVERABLE_EXTENSIONS,
    DELIVERABLE_SCAN_GLOB_PATTERNS,
    INTERMEDIATE_PATH_PREFIXES,
    SANDBOX_UPLOAD_DIR,
    SANDBOX_WORKDIR,
    has_code_delivery_intent,
    is_final_delivery_path,
    is_sandbox_internal_path,
    upgrade_delivery_semantics,
)
from app.domain.sessions.models.event import FileEvent, FileSyncStatus, MessageEvent, SandboxScanEvent
from app.domain.files.models.file import File
from app.domain.sessions.models.message import AttachmentImage
from app.domain.sessions.models.plan import Step
from app.domain.files.services.sync_worker import FileSyncJob
from app.domain.files.media.image_types import is_supported_image

if TYPE_CHECKING:
    from app.domain.agents.runtime.agent_task_runner import AgentTaskRunner

logger = logging.getLogger(__name__)

# 文件系统一致性保障配置(随交付职责迁移,Runner不再持有)
FILE_SIZE_BLOCK_THRESHOLD = 500 * 1024 * 1024  # 500MB 阻塞阈值(跳过同步)
FILE_CONTENT_SSE_MAX = 8 * 1024  # 8KB SSE回传上限
# file工具热路径沙箱调用超时(秒): stat/读取为轻量操作,正常<1s;沙箱无响应时
# 共享httpx客户端read=660s会挂死事件管道,超时降级为占位符(与FIND_FILES_TIMEOUT
# 同款防御语义)。文件同步类重操作不受此限制(已在后台Task执行)
FILE_HOTPATH_TIMEOUT_SECONDS = 30
ATTACHMENT_SYNC_CONCURRENCY = 3  # 附件并发同步度(避免沙箱httpx连接池耗尽)
FILE_SYNC_MAX_RETRIES = 2  # 文件同步OSS最大重试次数
# 多模态直发守卫: 单消息图片数量与原图体积上限
# 超限图片仅保留路径文本引用,LLM按附件决策树走视觉MCP工具路径
MAX_MESSAGE_IMAGES = 5
IMAGE_INPUT_MAX_RAW_BYTES = 20 * 1024 * 1024
# 单消息附件声明膨胀观测阈值(仅记warning不拦截): 源头治理下计划交付物通常
# 1-3个,超限多为过程文件混入声明的回潮信号(合法多交付物任务可豁免观测噪音)
ATTACHMENTS_INFLATION_WARN_THRESHOLD = 5

# 批次 38: 步骤结果文件路径自动提取正则(与 _plan_update_policy._FILE_PATH_PATTERN 对齐)
# 匹配 /home/ubuntu/xxx.csv 或 /tmp/xxx.txt 等绝对路径,用于 step.attachments 为空时兜底提取
# 批次45 \w → [\w\u4e00-\u9fff] 支持中日韩文字文件名(如"2026年1-5月出入库深度经营分析报告.docx")
# 根因: 原 \w 不匹配中文,导致中文文件名无法被正则提取 → 文件同步断裂 → session.files=0
STEP_RESULT_FILE_PATH_PATTERN = re.compile(r'/[\w\u4e00-\u9fff./\-]+\.\w{1,10}')


def sanitize_filename(filename: str) -> str:
    """清理文件名中的特殊字符，防止沙箱环境读取失败

    Args:
        filename: 文件名
    """
    sanitized = filename
    for char, replacement in [("\u201c", ""), ("\u201d", ""), ("\u2018", ""), ("\u2019", "")]:
        sanitized = sanitized.replace(char, replacement)
    sanitized = re.sub(r'[<>:"|?*]', '_', sanitized)
    if sanitized != filename:
        logger.info(f"Filename sanitized: {filename} -> {sanitized}")
    return sanitized


def get_stream_size(f: BinaryIO) -> int:
    """根据传递的文件流，获取计算文件的大小

    Args:
        f: 格式化参数
    """
    # 1.记录当前文件指针位置
    current_pos = f.tell()

    # 2.将指针移动到文件末尾, seek，0: 偏移量、2: 相对文件末尾
    f.seek(0, 2)

    # 3.获取当前位置，也就是文件大小
    size = f.tell()

    # 4.恢复指针到原始位置
    f.seek(current_pos)
    return size


def extract_deliverable_paths(step: Step) -> List[str]:
    """从步骤产出中提取交付物文件路径(批次 38 attachments 兜底提取)

    提取策略:
    1. step.attachments 非空时直接返回(LLM 已显式声明)
    2. step.attachments 为空时,从 step.result 文本中正则提取文件路径
    3. 过滤中间产物(/tmp/ /workspace/ .skill 等),仅保留交付物扩展名

    Args:
        step: 已完成的步骤对象

    Returns:
        去重后的交付物文件路径列表(可能为空)
    """
    # 1.LLM 已显式声明 attachments → 返回(硬过滤: 过程文件格式不交付)
    if step.attachments:
        return [
            fp for fp in step.attachments
            if fp and is_final_delivery_path(fp)
        ]

    # 2.step.result 为空 → 无法提取
    if not step.result:
        return []

    # 3.从 result 文本中正则提取文件路径
    raw_paths = STEP_RESULT_FILE_PATH_PATTERN.findall(step.result)
    if not raw_paths:
        return []

    # 4.过滤中间产物 + 扩展名白名单校验
    deliverable_paths: List[str] = []
    seen: set = set()
    for path in raw_paths:
        # 去重
        if path in seen:
            continue
        # 跳过中间产物路径
        if any(path.startswith(prefix) for prefix in INTERMEDIATE_PATH_PREFIXES):
            continue
        # 扩展名白名单校验(仅保留交付物类型)
        ext = os.path.splitext(path)[1].lower()
        if ext not in DELIVERABLE_EXTENSIONS:
            continue
        # .txt/.md/.json 仅同步工作目录下的(避免误同步日志/配置文件)
        if ext in (".txt", ".md", ".json") and not path.startswith(f"{SANDBOX_WORKDIR}/"):
            continue
        seen.add(path)
        deliverable_paths.append(path)

    return deliverable_paths


class DeliveryCoordinator:
    """文件交付链协调器(宿主Runner回指模式,行为与拆分前字节级一致)"""

    def __init__(self, runner: "AgentTaskRunner") -> None:
        self._r = runner

    # ---------- 沙箱侧同步(用户附件 → 沙箱) ----------

    async def sync_file_to_sandbox(self, file_id: str) -> Optional[File]:
        """根据文件id将文件从OSS下载并同步到沙箱

        Returns:
            File对象(filepath已更新为沙箱路径)，失败时返回None
        """
        try:
            file_data, file = await self._r._file_storage.download_file(file_id)
            filepath = f"{SANDBOX_UPLOAD_DIR}/{sanitize_filename(file.filename)}"
            tool_result = await self._r._sandbox.upload_file(file_data=file_data, filepath=filepath, filename=file.filename)
            if tool_result.success:
                file.filepath = filepath
                async with self._r._uow_factory() as uow:
                    await uow.file.save(file)
                return file
            logger.warning(f"File upload to sandbox failed: file_id={file_id}, filename={file.filename}")
        except Exception as e:
            logger.exception(f"AgentTaskRunner failed to sync file[{file_id}]: {str(e)}")
        return None

    async def sync_message_attachments_to_sandbox(self, event: MessageEvent) -> None:
        """并发将用户上传的附件从OSS同步到沙箱

        使用Semaphore控制并发度,避免沙箱httpx连接池耗尽(默认连接池上限10)。
        单个附件失败不影响其他,失败附件保留原始信息供调用方回退。

        Args:
            event: 事件对象
        """
        if not event.attachments:
            return

        semaphore = asyncio.Semaphore(ATTACHMENT_SYNC_CONCURRENCY)

        async def _sync_one(attachment: File) -> Optional[File]:
            async with semaphore:
                return await self._r._sync_file_to_sandbox(attachment.id)

        try:
            results = await asyncio.gather(
                *[_sync_one(att) for att in event.attachments],
                return_exceptions=True,
            )
            synced: List[File] = []
            for i, result in enumerate(results):
                original = event.attachments[i]
                if isinstance(result, Exception):
                    logger.warning(f"Attachment sync to sandbox failed, keeping original attachment info: id={original.id}, error={str(result)}")
                    synced.append(original)
                elif result:
                    synced.append(result)
                    async with self._r._uow_factory() as uow:
                        await uow.session.add_file(self._r._session_id, result)
                else:
                    logger.warning(f"Attachment sync to sandbox failed, keeping original attachment info: id={original.id}, filename={original.filename}")
                    synced.append(original)
            event.attachments = synced
        except Exception as e:
            logger.exception(f"AgentTaskRunner failed to concurrently sync message attachments to sandbox: {str(e)}")

    async def build_message_image_parts(self, event: MessageEvent) -> List[AttachmentImage]:
        """为多模态主LLM构建用户图片附件(压缩后data URL)

        仅当主LLM支持图像输入(supports_images)时执行: 从OSS下载图片附件
        (同步沙箱时的字节流已消费;图片体积小频率低,重复下载成本可接受),
        压缩后以AttachmentImage随Message传递,由ReActAgent每步注入user消息,
        生命周期与浏览器截图一致(注入→决策后驱逐→下步重注入)。

        守卫与降级:
        - 非图片附件/超数量上限/超体积上限: 跳过,保留路径文本引用与
          视觉MCP工具间接路径(非多模态LLM的原生工作方式)
        - 单图下载或压缩失败: 记录warning跳过,不阻塞其他附件与主流程

        Args:
            event: 事件对象
        """
        llm = getattr(self._r, "_llm", None)
        if not getattr(llm, "supports_images", False) or not event.attachments:
            return []
        compressor = getattr(self._r, "_image_compressor", None)
        if compressor is None:
            logger.warning("Image compression capability not enabled (skipping direct delivery of user image attachments)")
            return []
        images: List[AttachmentImage] = []
        for attachment in event.attachments:
            if len(images) >= MAX_MESSAGE_IMAGES:
                logger.warning(
                    f"Image attachments exceed limit ({len(event.attachments)}>{MAX_MESSAGE_IMAGES}), "
                    f"excess kept as text references only"
                )
                break
            if not is_supported_image(attachment.filename, attachment.mime_type):
                continue
            try:
                file_data, file_meta = await self._r._file_storage.download_file(attachment.id)
                raw_bytes = file_data.read()
                if len(raw_bytes) > IMAGE_INPUT_MAX_RAW_BYTES:
                    logger.warning(
                        f"Image attachment size exceeded ({len(raw_bytes)} bytes), skipped: {attachment.filename}"
                    )
                    continue
                data_url = compressor.compress_image_to_data_url(raw_bytes)
                if data_url:
                    images.append(AttachmentImage(name=attachment.filename, data_url=data_url))
            except Exception as e:
                logger.warning(
                    f"Failed to build image attachment[{attachment.filename}] (skipped, non-blocking): {e}"
                )
        if images:
            logger.info(f"Multimodal image attachments ready: {len(images)} image(s) ({[img.name for img in images]})")
        return images

    # ---------- 交付决策层(P1/P2/P4/P5,文件交付链路优化) ----------

    def get_attachment_paths(self) -> set:
        """P5附件语义集合(惰性初始化,兼容绕过__init__构造的测试实例)"""
        paths = getattr(self._r, "_attachment_paths", None)
        if paths is None:
            paths = set()
            self._r._attachment_paths = paths
        return paths

    def mark_attachment_path(self, filepath: str) -> None:
        """P5附件语义登记: 出现在任一attachments声明中的路径视为最终交付物

        Args:
            filepath: 文件路径
        """
        self.get_attachment_paths().add(filepath)

    async def deliver_file(self, filepath: str, source: str, is_final: bool) -> Optional[File]:
        """文件交付统一入口: 异步开启时元数据先行登记,否则降级同步上传

        Args:
            filepath: 沙箱中的文件路径
            source: 语义来源(P5): attachment(LLM声明附件) | scan(扫描发现)
            is_final: 交付物语义(P5): True=最终交付物;False=过程文件

        Returns:
            File快照(异步模式为SYNCING元数据,同步模式为SYNCED成品);
            空文件/超大文件/登记失败时返回None
        """
        # getattr防御: 兼容绕过__init__构造的测试实例(项目既有惯例)
        if getattr(self._r, "_file_sync_async", False):
            registered = await self._r._register_file_sync(filepath, source, is_final)
            if registered is not None:
                return registered
        return await self._r._sync_file_to_storage(filepath)

    async def register_file_sync(self, filepath: str, source: str, is_final: bool) -> Optional[File]:
        """决策层登记(P1/P2): 元数据先行,发现即落库SYNCING+推file事件+入队Worker

        幂等: 同路径重复登记仅做P5语义升级(attachment覆盖scan,final覆盖非final),
        不重复入队/推事件。登记异常降级返回None,由调用方回退同步路径。

        Args:
            filepath: 文件路径
            source: 来源
            is_final: 是否为最终结果
        """
        worker = getattr(self._r, "_file_sync_worker", None)
        if not getattr(self._r, "_file_sync_async", False) or worker is None:
            return None
        try:
            # 0.非沙箱路径防御(契约判据): 用户上传附件的外部原路径(UNC//host/...、
            # http(s)://...)被LLM复述进attachments的场景(会话b5e757f3实锤),
            # 该文件已存在于外部存储,"沙箱→OSS"同步对其必然404。
            # 登记即SYNCED(前端立即可见可下载),绝不入队。
            if not is_sandbox_internal_path(filepath):
                # BG(会话09adcb2a/c503ceac实证): 交付直链(OSS URL)被LLM复述进
                # attachments时,URL即既有交付实体的key——按key复用该实体(其id
                # 在files表可下载),防新建key为空的孤儿记录(下载必404且与
                # web交付卡片重复出卡);语义已达标时原样返回避免版本追加。
                try:
                    async with self._r._uow_factory() as uow:
                        delivered = await uow.session.get_file_by_key(
                            self._r._session_id, filepath,
                        )
                except Exception as e:
                    logger.debug(
                        f"External path key-based reuse lookup failed (degraded to external registration): {filepath}, error: {e}"
                    )
                    delivered = None
                if delivered is not None:
                    merged_source, merged_is_final = upgrade_delivery_semantics(
                        delivered.source, delivered.is_final, source, is_final,
                    )
                    if (delivered.source, delivered.is_final) == (merged_source, merged_is_final):
                        return delivered
                    delivered.source = merged_source
                    delivered.is_final = merged_is_final
                    await self._r._upsert_session_file(delivered)
                    return delivered
                external_file = File(
                    filepath=filepath,
                    filename=filepath.split("/")[-1],
                    sync_status="SYNCED",
                    source=source,
                    is_final=is_final,
                )
                await self._r._upsert_session_file(external_file)
                return external_file

            # 1.会话内幂等: 已登记路径仅按共享规则升级P5语义(契约单一定义点)
            known = self._r._known_sync_files.get(filepath)
            if known is not None:
                merged_source, merged_is_final = upgrade_delivery_semantics(
                    known.source, known.is_final, source, is_final,
                )
                # 以DB现值为基线合并语义: Worker可能已回写SYNCED/LOST终态,
                # 用内存态SYNCING快照覆写会把终态打回"同步中"(多声明/扫描与
                # Worker异步回写存在竞态,终态回写后无在途作业且Reconciler对
                # 已释放沙箱的会话无法自愈,状态将永久停留)
                latest = None
                try:
                    async with self._r._uow_factory() as uow:
                        latest = await uow.session.get_file_by_path(self._r._session_id, filepath)
                except Exception as e:
                    logger.debug(f"Failed to read current DB value on duplicate registration (falling back to in-memory overwrite): filepath={filepath}, error={e}")
                if latest is not None:
                    latest.source = merged_source
                    latest.is_final = merged_is_final
                    await self._r._upsert_session_file(latest)
                    self._r._known_sync_files[filepath] = latest
                    return latest
                known.source = merged_source
                known.is_final = merged_is_final
                await self._r._upsert_session_file(known)
                return known

            # 2.大小预检查: 元数据展示用;空文件/超大文件交由同步路径按现状语义处理
            try:
                size = await self._r._sandbox.get_file_size(filepath)
            except Exception as e:
                logger.debug(f"Pre-registration size pre-check failed (treating as 0, deferring to sync path): filepath={filepath}, error={e}")
                size = 0
            if size <= 0 or size > FILE_SIZE_BLOCK_THRESHOLD:
                # size<=0(含-1): 沙箱侧对不存在/异常文件返回非正值,预检查不通过
                # 即不登记不入队(会话b5e757f3实锤: -1漏过==0判据导致404死循环入队)
                return None

            # 3.元数据先行落库(P2): 发现即SYNCING,前端立即可见"同步中"
            registered = File(
                filepath=filepath,
                filename=filepath.split("/")[-1],
                size=size,
                sync_status="SYNCING",
                source=source,
                is_final=is_final,
            )
            await self._r._upsert_session_file(registered)
            self._r._known_sync_files[filepath] = registered

            # 4.推file_discovered事件(仅实时流不落库,历史回放由files接口提供)
            await self._r._emit_file_event(FileEvent(file=registered, status=FileSyncStatus.DISCOVERED))

            # 5.入队Worker(携带活沙箱引用,任务存续期免重挂)
            task = getattr(self._r, "_task", None)
            worker.enqueue(FileSyncJob(
                session_id=self._r._session_id,
                filepath=filepath,
                sandbox_id=self._r._sandbox.id,
                filename=registered.filename,
                size=size,
                source=source,
                is_final=is_final,
                file_id=registered.id,
                live_sandbox=self._r._sandbox,
                output_stream=task.output_stream if task else None,
            ))
            return registered
        except Exception as e:
            logger.warning(
                f"File async registration failed (degraded to sync path): filepath={filepath}, error={e}"
            )
            return None

    async def upsert_session_file(self, file: File) -> None:
        """按路径原子覆写文件记录(repository行锁保证原子性,移除旧记录+追加新记录)

        Args:
            file: 文件对象
        """
        async with self._r._uow_factory() as uow:
            await uow.session.upsert_file(self._r._session_id, file)

    async def emit_file_event(self, event: FileEvent) -> None:
        """推送文件状态事件到任务输出流(仅SSE实时展示,不持久化DB)

        Args:
            event: 事件对象
        """
        task = getattr(self._r, "_task", None)
        if task is None:
            return
        try:
            await task.output_stream.put(event.model_dump_json())
        except Exception as e:
            logger.debug(f"Failed to push file event (non-blocking for task flow): {event.file.filepath}, error: {e}")

    async def scan_incremental_deliverables(self) -> None:
        """P4渐进上传: 步骤完成边界增量扫描工作目录,新交付物立即登记后台同步

        以已登记集合(_known_sync_files)为增量游标,丢失窗口从"整个会话"缩到
        "单步骤";SUMMARIZING尾部扫描退化为兜底。异常静默降级不阻塞事件流。
        """
        if not getattr(self._r, "_file_sync_async", False):
            return
        try:
            for pattern in DELIVERABLE_SCAN_GLOB_PATTERNS:
                try:
                    result = await self._r._sandbox.find_files(SANDBOX_WORKDIR, pattern)
                except Exception as e:
                    logger.debug(f"Step incremental scan glob[{pattern}] failed, skipped: {e}")
                    continue
                paths = (
                    result.data
                    if result and result.success and isinstance(result.data, list)
                    else []
                )
                for path in paths:
                    if not isinstance(path, str) or path in self._r._known_sync_files:
                        continue
                    # 过滤中间产物路径(与SUMMARIZING扫描口径一致)
                    if any(path.startswith(prefix) for prefix in INTERMEDIATE_PATH_PREFIXES):
                        continue
                    # P5: 未出现在任何attachments声明的扫描文件视为过程文件
                    await self._r._register_file_sync(
                        path, source="scan", is_final=path in self.get_attachment_paths(),
                    )
        except Exception as e:
            logger.warning(f"Step incremental scan failed (degraded, SUMMARIZING fallback): {e}")

    def spawn_file_sync_background(self, filepath: str) -> None:
        """file工具事件的OSS同步后台化(P0): 上传不再阻塞事件热路径

        生产根因(会话a419e1c9): OSS网关抖动时同步上传阻塞事件管道20分钟+,
        任务被300s无事件看门狗误杀。此处保持原同步语义(每次上传最新内容、
        失败PENDING降级由sync_file_to_storage内部处理),仅改为后台Task执行。
        - 异常全部吞并仅记warning,不向事件流传播(同步失败≠任务失败)
        - 任务集合持有强引用防GC,完成即自移除
        - 同路径上传串行化: 保证最后一次写文件事件的内容最终落盘
        - 会话停止后残留任务允许自然完成: 文件落OSS对已完结会话仍有价值

        双通道去重(生产fc68a57版本共存回归修复): 同步登记_known_sync_files,
        防止步骤增量扫描/附件兜底对同路径二次登记——版本共存语义(同路径
        SYNCED多版本保留)会把双通道重复上传显性化为"报告.html"+"报告(v2).html"
        同内容重复交付物。占位快照仅用于扫描幂等拦截;附件声明的语义升级走
        register_file_sync已知路径分支(读DB现值原位合并,不重传不新增记录)。

        Args:
            filepath: 文件路径
        """
        # 双通道去重: 先登记幂等游标再启动后台任务(登记必须同步完成,
        # 确保晚于此的步骤扫描必然跳过同路径)
        if filepath not in self._r._known_sync_files:
            self._r._known_sync_files[filepath] = File(
                filepath=filepath,
                filename=filepath.split("/")[-1],
                sync_status="SYNCING",
            )

        tasks = getattr(self._r, "_bg_file_sync_tasks", None)
        if tasks is None:
            tasks = set()
            self._r._bg_file_sync_tasks = tasks

        # 同路径串行化: 每个写文件事件都触发一次"上传最新内容", 并发执行会因
        # 完成顺序不定让较早快照后落盘(同对象键被旧内容覆盖)。按路径链式排队,
        # 保证最后一次事件对应的最新内容最终生效。
        chains = getattr(self._r, "_bg_file_sync_chain", None)
        if chains is None:
            chains = {}
            self._r._bg_file_sync_chain = chains
        prev_task = chains.get(filepath)

        async def _run(previous: Optional[asyncio.Task]) -> None:
            if previous is not None:
                try:
                    await previous
                except Exception:
                    pass  # 前序上传失败不阻断本次
            try:
                await self._r._sync_file_to_storage(filepath)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(
                    f"Background file sync to OSS failed (task event stream unaffected): "
                    f"session={self._r._session_id}, filepath={filepath}, error={e}"
                )

        def _cleanup(done: asyncio.Task) -> None:
            tasks.discard(done)
            if chains.get(filepath) is done:
                chains.pop(filepath, None)

        try:
            task = asyncio.create_task(_run(prev_task))
            tasks.add(task)
            chains[filepath] = task
            task.add_done_callback(_cleanup)
        except RuntimeError:
            # 事件循环已关闭(应用停机): 无法后台同步,由对账恢复兜底
            logger.warning(f"Cannot create background file sync task (event loop may be closed): filepath={filepath}")

    async def sync_file_to_storage(
        self, filepath: str, max_retries: int = FILE_SYNC_MAX_RETRIES,
    ) -> Optional[File]:
        """将沙箱中指定的文件路径数据同步到存储桶中(写入顺序+大小预检查+重试)

        写入顺序: 大小预检查 → 下载沙箱文件 → 上传OSS(持久层优先) → 更新DB
        失败处理: OSS上传失败时保留沙箱文件,标记sync_status=PENDING,不删除沙箱文件

        Args:
            filepath: 沙箱中的文件路径
            max_retries: 同步失败后的最大重试次数

        Returns:
            同步成功的File对象,失败时返回None
        """
        # 1.本轮路径登记占位: 无既有登记时先生成本轮唯一id (写在所有await之前,
        # 避免并发同步各自生成id); 后续上传复用同一id/对象键, 覆盖同一对象与同一files行。
        # 跨轮由新Runner实例持有空登记表, 仍按版本共存语义保留历史版本。
        known_files = getattr(self._r, "_known_sync_files", None)
        known = known_files.get(filepath) if isinstance(known_files, dict) else None
        if isinstance(known_files, dict) and known is None:
            known = File(
                filepath=filepath,
                filename=filepath.split("/")[-1],
                sync_status="SYNCING",
            )
            known_files[filepath] = known
        reuse_id = getattr(known, "id", "") or ""

        # 2.大小预检查(避免大文件阻塞沙箱httpx连接)
        file_size = 0
        try:
            file_size = await self._r._sandbox.get_file_size(filepath)
            if file_size > FILE_SIZE_BLOCK_THRESHOLD:
                logger.warning(f"File too large, sync skipped: filepath={filepath}, size={file_size}")
                async with self._r._uow_factory() as uow:
                    existing = await uow.session.get_file_by_path(self._r._session_id, filepath)
                    if not existing:
                        pending_file = File(
                            filepath=filepath,
                            filename=filepath.split("/")[-1],
                            size=file_size,
                            sync_status="PENDING",
                        )
                        await uow.session.add_file(self._r._session_id, pending_file)
                return None
            if file_size == 0:
                logger.warning(f"File size is 0, sync skipped: filepath={filepath}")
                return None
        except Exception as e:
            logger.debug(f"File size pre-check failed (degraded, no pre-check): filepath={filepath}, error={str(e)}")

        # 3.重试循环: 下载沙箱→上传OSS→更新DB
        for attempt in range(max_retries + 1):
            try:
                # 下载沙箱文件
                file_data = await self._r._sandbox.download_file(filepath)

                # 上传OSS(持久层优先,成功后才更新业务层)
                filename = filepath.split("/")[-1]
                upload_file = UploadFile(
                    file=file_data,
                    filename=filename,
                    size=get_stream_size(file_data),
                )
                file = await self._r._file_storage.upload_file(upload_file, file_id=reuse_id)
                file.filepath = filepath
                file.sync_status = "SYNCED"

                # OSS成功后更新DB: 按路径原子覆写文件记录(单事务行锁)
                async with self._r._uow_factory() as uow:
                    await uow.session.upsert_file(self._r._session_id, file)
                # 回写本轮登记游标: 后续同步复用同一id/对象键, 不再新增副本
                if isinstance(known_files, dict):
                    known_files[filepath] = file
                return file
            except Exception as e:
                if attempt < max_retries:
                    wait = 0.5 * (2 ** attempt)  # 指数退避: 0.5s, 1s, 2s
                    logger.warning(
                        f"File sync to OSS failed (attempt {attempt + 1}), retrying in {wait}s: "
                        f"filepath={filepath}, error={str(e)}"
                    )
                    await asyncio.sleep(wait)
                else:
                    logger.exception(
                        f"File sync to OSS failed (retried {max_retries} times), marking PENDING: "
                        f"filepath={filepath}, error={str(e)}"
                    )
                    # 标记为PENDING,供后续补偿恢复
                    try:
                        async with self._r._uow_factory() as uow:
                            existing = await uow.session.get_file_by_path(self._r._session_id, filepath)
                            if not existing:
                                pending_file = File(
                                    filepath=filepath,
                                    filename=filepath.split("/")[-1],
                                    size=file_size,
                                    sync_status="PENDING",
                                )
                                await uow.session.add_file(self._r._session_id, pending_file)
                    except Exception as mark_e:
                        logger.error(f"Failed to mark PENDING: filepath={filepath}, error={str(mark_e)}")
        return None

    async def sync_message_attachments_to_storage(self, event: MessageEvent) -> None:
        """并发将消息附件从沙箱同步到OSS,过滤同步失败的占位文件

        使用Semaphore控制并发度,避免沙箱httpx连接池耗尽。
        同步失败的附件(0B文件/沙箱中不存在)被过滤丢弃,而非保留占位File,
        防止前端渲染出"· 0 B"的空文件条目(根因:占位File默认size=0,filename="")。

        Args:
            event: 事件对象
        """
        if not event.attachments:
            return

        # P5交付物分类(仅assistant交付语义;user附件是用户上传件不适用):
        # 1.可交付格式(交付链路识别的格式, 含.md/.txt等文本) → 直接交付
        # 2.非交付格式但用户消息表达编程/可视化意图(.py/.mmd等源码/技术产物)
        #   → 尊重LLM显式声明交付(交付语义应由任务意图决定)
        # 3.其余 → 过滤(过程/临时文件降级折叠,不进入交付链路)
        # 设计动机: md/txt已按用户要求放开为合法最终交付物;
        # 仍需保留意图门槛, 防办公场景LLM声明的gen_ppt.py等过程脚本混入交付列表
        if event.role == "assistant":
            # 观测护栏(不拦截): 单消息attachments超阈值提示交付膨胀回潮信号,
            # 正常源头治理下计划交付物通常1-3个;超限多为LLM把过程文件塞进声明,
            # 记warning供提示词治理效果回归观测(合法多交付物任务不受影响)
            if len(event.attachments) > ATTACHMENTS_INFLATION_WARN_THRESHOLD:
                logger.warning(
                    f"Single message attachment declarations exceed threshold (delivery inflation regression observation): "
                    f"session={self._r._session_id}, count={len(event.attachments)}, "
                    f"files={[a.filepath for a in event.attachments]}"
                )
            # getattr防御: 部分单测绕过__init__构造实例(无_user_message_text),此时按无意图处理
            user_text = getattr(self._r, "_user_message_text", "")
            intent_hit = has_code_delivery_intent(user_text)
            deliverable_atts: List[File] = []
            filtered_paths: List[str] = []
            intent_paths: List[str] = []
            for att in event.attachments:
                if is_final_delivery_path(att.filepath):
                    deliverable_atts.append(att)  # 态1: 可交付格式直接交付
                elif intent_hit:
                    intent_paths.append(att.filepath)  # 态2: 意图豁免,尊重声明交付
                    deliverable_atts.append(att)
                else:
                    filtered_paths.append(att.filepath)  # 态3: 过程文件过滤
            if intent_paths:
                logger.info(
                    f"User message hit coding/visualization delivery intent, respecting declared delivery for non-standard deliverable format attachments: "
                    f"{intent_paths}"
                )
            if filtered_paths:
                logger.info(
                    f"Following attachments are not final deliverable format, filtered from delivery list (intermediate files): {filtered_paths}"
                )
            if not deliverable_atts:
                event.attachments = []
                return
            event.attachments = deliverable_atts

        semaphore = asyncio.Semaphore(ATTACHMENT_SYNC_CONCURRENCY)

        async def _sync_one(attachment: File) -> Optional[File]:
            async with semaphore:
                # P5: 消息附件声明即最终交付物语义
                self._r._mark_attachment_path(attachment.filepath)
                return await self._r._deliver_file(
                    attachment.filepath, source="attachment", is_final=True,
                )

        try:
            results = await asyncio.gather(
                *[_sync_one(att) for att in event.attachments],
                return_exceptions=True,
            )
            synced: List[File] = []
            failed_paths: List[str] = []
            for i, result in enumerate(results):
                original = event.attachments[i]
                if isinstance(result, Exception):
                    failed_paths.append(original.filepath)
                elif result:
                    synced.append(result)
                else:
                    # 同步失败(0B文件/沙箱中不存在): 丢弃占位File,不展示给用户
                    failed_paths.append(original.filepath)
            if failed_paths:
                logger.warning(f"Following attachments failed to sync to storage bucket, removed from delivery list: {failed_paths}")
            event.attachments = synced
        except Exception as e:
            logger.exception(f"AgentTaskRunner failed to concurrently sync message attachments to storage bucket: {str(e)}")

    # ---------- 扫描兜底与SSE保护 ----------

    async def handle_sandbox_scan_event(self, event: SandboxScanEvent) -> None:
        """处理沙箱扫描事件: 并发同步扫描发现的交付物到OSS+DB(批次45 )

        Flow在SUMMARIZING阶段session.files为空时主动扫描沙箱,通过SandboxScanEvent
        回传路径。本方法并发调用sync_file_to_storage将文件同步到OSS+DB,
        使session.files在重新查询时能返回已同步的交付物。

        异常容错: 单个文件同步失败不影响其他文件(gather return_exceptions=True)。

        Args:
            event: 事件对象
        """
        if not event.file_paths:
            return
        # 最终交付格式硬过滤(双保险: 扫描子集已按白名单,防御上游过滤缺失)
        deliverable_paths = [fp for fp in event.file_paths if is_final_delivery_path(fp)]
        if not deliverable_paths:
            return
        logger.info(
            f"Concurrently syncing {len(deliverable_paths)} sandbox scan deliverables: "
            f"{deliverable_paths}"
        )
        semaphore = asyncio.Semaphore(ATTACHMENT_SYNC_CONCURRENCY)

        async def _sync_one(fp: str):
            async with semaphore:
                # P5: 扫描发现且未被attachments声明的文件视为过程文件
                return await self._r._deliver_file(
                    fp, source="scan", is_final=fp in self.get_attachment_paths(),
                )

        sync_results = await asyncio.gather(
            *[_sync_one(fp) for fp in deliverable_paths],
            return_exceptions=True,
        )
        success = sum(
            1 for r in sync_results
            if r is not None and not isinstance(r, Exception)
        )
        logger.info(
            f"Sandbox scan deliverables sync completed: {success}/{len(deliverable_paths)}"
        )

    async def read_file_content_with_protection(self, filepath: str) -> str:
        """读取沙箱文件内容并应用SSE载荷保护

        分级策略:
        - 超大文件(>500MB): 仅回传元信息,不读取content
        - 中等文件(>8KB): 截断回传前N字符
        - 小文件/预检查失败: 完整回传(降级到原流程)

        超时保护: stat/读取均为轻量沙箱调用,超时(FILE_HOTPATH_TIMEOUT_SECONDS)
        按既有异常语义降级(占位符/降级读取),防止无响应沙箱经共享httpx客户端
        (read=660s)挂死file工具事件热路径(P2,与P0同型风险的收尾防御)。

        Args:
            filepath: 文件路径
        """
        try:
            file_size = await asyncio.wait_for(
                self._r._sandbox.get_file_size(filepath),
                timeout=FILE_HOTPATH_TIMEOUT_SECONDS,
            )
        except Exception as e:
            logger.debug(f"Failed to get file size, degraded to full read: filepath={filepath}, error={str(e)}")
            file_size = -1

        # 超大文件: 仅回传元信息,避免下载阻塞SSE
        if file_size > FILE_SIZE_BLOCK_THRESHOLD:
            logger.warning(f"File too large, SSE returns metadata only: filepath={filepath}, size={file_size}")
            return f"(文件过大: {file_size}字节,请使用shell工具分块读取)"

        # 读取文件内容
        try:
            file_read_result = await asyncio.wait_for(
                self._r._sandbox.read_file(filepath),
                timeout=FILE_HOTPATH_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.warning(
                f"Sandbox file read timed out (>{FILE_HOTPATH_TIMEOUT_SECONDS}s, sandbox unresponsive suspected): "
                f"filepath={filepath}, returning placeholder"
            )
            return "(读取文件失败)"
        except Exception as e:
            logger.warning(f"Failed to read sandbox file: filepath={filepath}, error={str(e)}")
            return "(读取文件失败)"

        content: str = (file_read_result.data or {}).get("content", "") if file_read_result else ""

        # 中等文件: 截断保护
        if len(content) > FILE_CONTENT_SSE_MAX:
            logger.info(f"File content exceeds SSE limit, truncated: filepath={filepath}, total={len(content)}")
            return content[:FILE_CONTENT_SSE_MAX] + f"\n...(truncated, total {len(content)} chars)"

        return content