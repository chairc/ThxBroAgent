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

"""Docker 沙箱实现。

管理会话沙箱容器的创建、文件读写、命令执行、VNC 与销毁。
"""
import io
import logging
import shlex
from typing import Optional, BinaryIO

import httpx

from app.domain.agents.models.tool_result import ToolResult

logger = logging.getLogger(__name__)

# S4.1 主机名→IP解析TTL缓存(替代alru_cache永久缓存):
# Swarm VIP变更/容器重建后60秒内自愈,避免持续命中已销毁容器的旧地址

class DockerSandboxFilesMixin:
    """Docker 沙箱适配器的files职责。"""

    async def read_file(
            self,
            filepath: str,
            start_line: Optional[int] = None,
            end_line: Optional[int] = None,
            sudo: bool = False,
            max_length: int = 10000
    ) -> ToolResult:
        """读取沙箱文件内容

        Args:
            filepath: 文件路径
            start_line: 起始行号
            end_line: 结束行号
            sudo: 是否以超级权限读取
            max_length: 最大返回字符数

        Returns:
            ToolResult: 文件内容
        """
        response = await self.client.post(
            f"{self._base_url}/api/file/read-file",
            json={
                "filepath": filepath,
                "start_line": start_line,
                "end_line": end_line,
                "sudo": sudo,
                "max_length": max_length,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def write_file(
            self,
            filepath: str,
            content: str,
            append: bool = False,
            leading_newline: bool = False,
            trailing_newline: bool = False,
            sudo: bool = False,
    ) -> ToolResult:
        """写入沙箱文件

        Args:
            filepath: 文件路径
            content: 写入内容
            append: 是否追加
            leading_newline: 写入前是否加空行
            trailing_newline: 写入后是否加空行
            sudo: 是否以超级权限写入

        Returns:
            ToolResult: 写入结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/file/write-file",
            json={
                "filepath": filepath,
                "content": content,
                "append": append,
                "leading_newline": leading_newline,
                "trailing_newline": trailing_newline,
                "sudo": sudo,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def replace_in_file(
            self,
            filepath: str,
            old_str: str,
            new_str: str,
            sudo: bool = False,
    ) -> ToolResult:
        """替换文件内容

        Args:
            filepath: 文件路径
            old_str: 原文本
            new_str: 新文本
            sudo: 是否以超级权限写入

        Returns:
            ToolResult: 替换结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/file/replace-in-file",
            json={
                "filepath": filepath,
                "old_str": old_str,
                "new_str": new_str,
                "sudo": sudo,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def search_in_file(self, filepath: str, regex: str, sudo: bool = False) -> ToolResult:
        """按正则检索文件内容

        Args:
            filepath: 文件路径
            regex: 正则表达式
            sudo: 是否以超级权限读取

        Returns:
            ToolResult: 检索结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/file/search-in-file",
            json={
                "filepath": filepath,
                "regex": regex,
                "sudo": sudo,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def find_files(self, dir_path: str, glob_pattern: str) -> ToolResult:
        """按 glob 模式查找文件

        Args:
            dir_path: 目录路径
            glob_pattern: glob 模式

        Returns:
            ToolResult: 匹配文件列表
        """
        try:
            response = await self.client.post(
                f"{self._base_url}/api/file/find-files",
                json={
                    "dir_path": dir_path,
                    "glob_pattern": glob_pattern,
                },
                timeout=self._FIND_FILES_TIMEOUT,
            )
        except httpx.TimeoutException as e:
            logger.warning(
                f"find_files HTTP call timed out (>{self._FIND_FILES_TIMEOUT}s): "
                f"dir_path={dir_path}, pattern={glob_pattern}, error={e}"
            )
            return ToolResult(
                success=False,
                message=(
                    f"在沙箱中查找文件超时(>{self._FIND_FILES_TIMEOUT}s)："
                    f"dir_path={dir_path}, pattern={glob_pattern}。"
                    f"请缩小搜索范围或更换为更具体的目录"
                ),
            )
        return ToolResult.from_sandbox(**response.json())

    async def list_files(self, dir_path: str) -> ToolResult:
        """列出目录内容

        Args:
            dir_path: 目录路径

        Returns:
            ToolResult: 文件列表
        """
        return await self.find_files(dir_path, "*")

    async def check_file_exists(self, filepath: str) -> ToolResult:
        """判断文件是否存在

        Args:
            filepath: 文件路径

        Returns:
            ToolResult: 存在性结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/file/check-file-exists",
            json={
                "filepath": filepath,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def delete_file(self, filepath: str) -> ToolResult:
        """删除文件

        Args:
            filepath: 文件路径

        Returns:
            ToolResult: 删除结果
        """
        response = await self.client.post(
            f"{self._base_url}/api/file/delete-file",
            json={
                "filepath": filepath,
            }
        )
        return ToolResult.from_sandbox(**response.json())

    async def upload_file(
            self,
            file_data: BinaryIO,
            filepath: str,
            filename: str = None,
    ) -> ToolResult:
        """上传文件到沙箱

        Args:
            file_data: 文件二进制流
            filepath: 目标路径
            filename: 文件名

        Returns:
            ToolResult: 上传结果
        """
        # 1.预配置上传数据
        files = {"file": (filename or "upload", file_data, "application/octet-stream")}
        data = {"filepath": filepath}

        # 2.发起请求上传数据获取响应
        response = await self.client.post(
            f"{self._base_url}/api/file/upload-file",
            files=files,
            data=data,
        )
        return ToolResult.from_sandbox(**response.json())

    async def download_file(self, filepath: str) -> BinaryIO:
        """从沙箱下载文件

        Args:
            filepath: 文件路径

        Returns:
            BinaryIO: 文件二进制流
        """
        response = await self.client.get(
            f"{self._base_url}/api/file/download-file",
            params={"filepath": filepath}
        )
        response.raise_for_status()

        return io.BytesIO(response.content)

    async def get_file_size(self, filepath: str) -> int:
        """获取沙箱文件大小

        Args:
            filepath: 文件路径

        Returns:
            int: 文件字节数；失败返回 -1
        """
        try:
            response = await self.client.post(
                f"{self._base_url}/api/shell/exec-command",
                json={
                    "session_id": "file_size_check",
                    "exec_dir": "/",
                    "command": f"stat -c %s {shlex.quote(filepath)} 2>/dev/null || echo -1",
                },
            )
            result = ToolResult.from_sandbox(**response.json())
            if result.success and result.data:
                output = (result.data.get("output") or "").strip()
                if output and output != "-1":
                    try:
                        return int(output)
                    except ValueError:
                        return -1
            return -1
        except Exception as e:
            logger.debug(f"Failed to get file size: filepath={filepath}, error={str(e)}")
            return -1

