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

"""桌面端版本管理路由(AV轮): 管理端发布/历史/删除 + 匿名最新版查询

路由前缀: /desktop, tags=["桌面端版本"]
- 管理端子路由 /admin/desktop-releases: 上传EXE→OSS+发布登记、发布历史、删除记录
- 匿名 GET /desktop/latest-release: 桌面端启动时拉取最新版本比对引导升级
  (AuthMiddleware白名单放行, 见 interfaces/middleware/auth.py; 白名单路径为
  /api/desktop/latest-release, 该子路由挂在无鉴权router下而非admin_router)

鉴权: 管理端端点由路由策略 admin.releases.read/write 判定;
latest-release 免鉴权
(未登录的桌面端也需引导升级, 且响应仅含版本元信息无敏感数据)。
"""
import logging
import re
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.application.admin.models import PaginationMeta
from app.application.files.service import FileService
from app.domain.desktop_release.models.desktop_release import DesktopRelease
from app.interfaces.schemas import Response
from app.bootstrap.wiring.files import get_file_service
from app.infrastructure.storage.postgres import get_uow
from app.core.i18n import localized

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/desktop", tags=["桌面端版本"])

# 语义化版本号(x.y.z, 三段数字), 与桌面端main.js本地比较逻辑对齐
_VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


async def _to_release_item(release: DesktopRelease, file_service: FileService) -> dict:
    """发布记录领域模型→接口条目(读取时现签下载URL)"""
    file_url = release.file_url
    if release.file_id:
        try:
            file_url = await file_service.get_download_url(release.file_id)
        except Exception as e:
            # 预签名失败不阻断版本查询: 回退存储的对象键/历史直链
            logger.warning(
                f"Desktop release [{release.version}] download URL generation failed, falling back to file_url: {e}"
            )
    return {
        "id": release.id,
        "version": release.version,
        "notes": release.notes,
        "file_url": file_url,
        "filename": release.filename,
        "file_size": release.file_size,
        "created_at": release.created_at.isoformat() if release.created_at else "",
    }


@router.get(
    path="/latest-release",
    summary="最新版本查询(匿名, 桌面端启动升级检查)",
    description=(
        "桌面端EXE启动时轮询本端点, 与本地app.getVersion()语义化比对, "
        "远端版本更新时弹窗引导用户下载升级; 未发布过版本时data为空对象, 客户端静默跳过"
    ),
)
async def get_latest_release(
        file_service: FileService = Depends(get_file_service),
) -> Response:
    """返回最新发布记录(无记录时data为空对象, 项目全局约定)

    Args:
        file_service: 文件服务(用于生成预签名下载URL)
    """
    async with get_uow() as uow:
        release: Optional[DesktopRelease] = await uow.desktop_release.get_latest()
    return Response.success(
        data=await _to_release_item(release, file_service) if release else None,
    )


# ── 管理端子路由: 发布管理(前缀对齐admin路由惯例) ──────────────
admin_router = APIRouter(prefix="/admin/desktop-releases", tags=["管理端-桌面端版本"])


@admin_router.post(
    path="",
    summary="上传EXE新版本(安装包→对象存储+发布登记)",
    description=(
        "管理员上传桌面端EXE安装包: 安装包本体经FileService上传对象存储(files表登记), "
        "随后登记发布记录; 版本号全局唯一, 重复发布须先删除旧记录"
    ),
)
async def upload_desktop_release(
        file: UploadFile = File(..., description="EXE安装包(.exe)"),
        version: str = Form(..., description="版本号(x.y.z, 与安装包一致)"),
        notes: str = Form("", description="发布说明(升级引导时展示给用户)"),
        file_service: FileService = Depends(get_file_service),
):
    """上传安装包并登记发布记录(版本号唯一, 格式/扩展名前置校验)

    Args:
        file: 文件对象
        version: 版本号
        notes: 备注
        file_service: 文件服务
    """
    version = version.strip()
    # 1.入参校验: 版本号三段数字(与桌面端本地比较逻辑对齐)、安装包扩展名
    if not _VERSION_PATTERN.match(version):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The version must be three numeric segments in x.y.z form (e.g. 0.3.24)",
        )
    if not (file.filename or "").lower().endswith(".exe"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only .exe installers can be uploaded",
        )

    # 2.唯一性预检: 同版本号已存在直接409(免上传后回滚OSS)
    async with get_uow() as uow:
        existing = await uow.desktop_release.get_by_version(version)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=localized("Version {version} has already been released, change the version number or delete the existing record first", version=version),
        )

    # 3.安装包上传对象存储(files表登记, key为对象键, 读取时现签下载URL)
    fileinfo = await file_service.upload_file(upload_file=file)

    # 4.发布登记
    release = DesktopRelease(
        version=version,
        notes=notes.strip(),
        file_id=fileinfo.id,
        file_url=fileinfo.key,
        filename=fileinfo.filename,
        file_size=fileinfo.size,
    )
    async with get_uow() as uow:
        await uow.desktop_release.save(release)
    logger.info(
        f"Admin published desktop release [{version}]: file={fileinfo.filename}, "
        f"size={fileinfo.size}, file_id={fileinfo.id}"
    )
    return Response.success(msg=f"版本 {version} 发布成功", data=await _to_release_item(release, file_service))


@admin_router.get(path="", summary="发布历史列表(发布时间倒序)")
async def list_desktop_releases(
        page: Optional[int] = Query(default=None, ge=1, description="页码(从1开始,不传则返回最近50条)"),
        page_size: Optional[int] = Query(default=None, ge=1, le=100, description="每页数量(1-100)"),
        file_service: FileService = Depends(get_file_service),
):
    """列出桌面端发布包

    Args:
        page: 页码（不传则返回最近50条，保持兼容）
        page_size: 每页数量
        file_service: 文件服务(用于生成预签名下载URL)
    """
    pagination = None
    async with get_uow() as uow:
        if page is not None or page_size is not None:
            current_page = page or 1
            size = page_size or 20
            total = await uow.desktop_release.count_all()
            releases = await uow.desktop_release.list_all(limit=size, offset=(current_page - 1) * size)
            pagination = PaginationMeta(
                page=current_page,
                page_size=size,
                total=total,
                total_pages=max(1, (total + size - 1) // size),
            )
        else:
            releases = await uow.desktop_release.list_all(limit=50)
            total = len(releases)
    items = [await _to_release_item(r, file_service) for r in releases]
    return Response.success(data={
        "releases": items,
        "total": total,
        "pagination": pagination.model_dump() if pagination else None,
    })


@admin_router.delete(path="/{release_id}", summary="删除发布记录(不删对象存储安装包)")
async def delete_desktop_release(release_id: str):
    """删除桌面端发布包

    Args:
        release_id: 发布包 ID
    """
    async with get_uow() as uow:
        existing = await uow.desktop_release.get_by_id(release_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=localized("Release record [{release_id}] not found", release_id=release_id),
            )
        deleted = await uow.desktop_release.delete(release_id)
    logger.info(f"Admin deleted desktop release record [{existing.version}] ({release_id}), rows deleted={deleted}")
    return Response.success(msg=f"已删除版本 {existing.version} 的发布记录", data={"deleted": deleted > 0})