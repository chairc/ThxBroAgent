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

"""文件接口路由。

提供文件上传、元数据查询与下载接口。
"""
import logging
import mimetypes
import urllib.parse

from fastapi import APIRouter, UploadFile, File, Depends
from starlette.responses import StreamingResponse

from app.application.files.service import FileService
from app.domain.files.models.file import File as FileInfo
from app.interfaces.schemas import Response
from app.bootstrap.wiring.files import get_file_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/files", tags=["文件模块"])


@router.post(
    path="",
    response_model=Response[FileInfo],
    summary="对话文件上传接口",
    description="在对话接口中，将文件上传到cos对象存储和沙箱中"
)
async def upload_file(
        file: UploadFile = File(...),
        file_service: FileService = Depends(get_file_service),
) -> Response[FileInfo]:
    """文件上传接口，传递文件返回文件的File信息

    Args:
        file: 文件对象
        file_service: 文件服务
    """
    fileinfo = await file_service.upload_file(upload_file=file)
    return Response.success(
        msg="上传文件成功",
        data=fileinfo,
    )


@router.get(
    path="/{file_id}",
    response_model=Response[FileInfo],
    summary="获取文件信息接口",
    description="获取指定会话中对应文件的基础信息",
)
async def get_file_info(
        file_id: str,
        file_service: FileService = Depends(get_file_service),
) -> Response[FileInfo]:
    """获取指定会话中对应文件的基础信息

    Args:
        file_id: 文件 ID
        file_service: 文件服务
    """
    fileinfo = await file_service.get_file_info(file_id)
    return Response.success(
        msg="获取文件信息成功",
        data=fileinfo,
    )


@router.get(
    path="/{file_id}/download-url",
    summary="文件直链解析接口",
    description=(
        "解析文件在对象存储上的浏览器直链,前端直连OSS下载,"
        "绕开API中转(根治大文件代理下载超时504);"
        "不可直连(未同步/URL乱码)时返回422,前端应回退常规代理下载"
    ),
)
async def get_download_url(
        file_id: str,
        file_service: FileService = Depends(get_file_service),
) -> Response[dict]:
    """解析指定文件的OSS直链URL

    Args:
        file_id: 文件 ID
        file_service: 文件服务
    """
    url = await file_service.get_download_url(file_id)
    return Response.success(
        msg="获取文件直链成功",
        data={"url": url},
    )


@router.get(
    path="/{file_id}/download",
    summary="文件下载接口",
    description="从沙箱or对象存储中下载指定的文件到本地",
)
async def download_file(
        file_id: str,
        file_service: FileService = Depends(get_file_service),
) -> StreamingResponse:
    """下载指定会话中的指定文件

    Args:
        file_id: 文件 ID
        file_service: 文件服务
    """
    # 1.调用服务获取文件源数据
    file_data, fileinfo = await file_service.download_file(file_id)

    # 2.对文件中的中文名字进行url编码
    encoded_filename = urllib.parse.quote(fileinfo.filename)

    # 3.返回文件流数据
    # mime_type为空时按扩展名推导: 历史交付物上传时未记录mime,空值会让
    # StreamingResponse退化为text/plain——html经iframe预览被当作纯文本
    # 显示源码(会话7a37d13e实锤);推导失败兜底octet-stream触发下载
    media_type = fileinfo.mime_type or (
        mimetypes.guess_type(fileinfo.filename or "")[0] or "application/octet-stream"
    )
    return StreamingResponse(
        content=file_data,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=utf-8''{encoded_filename}",
            "Content-Length": str(fileinfo.size)
        }
    )