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

"""文件库 Agent 工具包。

提供文件库列表、检索、读取、新建与修改能力；所有读写经 DriveService
与服务层权限校验，修改操作额外要求用户已授予会话级写入授权。
"""
import logging
from typing import TYPE_CHECKING, List, Optional

from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool, tool
from app.domain.drive.services.write_grants import has_agent_write_grant

if TYPE_CHECKING:
    from app.domain.ports.agents.drive import DriveAgentPort

logger = logging.getLogger(__name__)

# 单次读取返回给 LLM 的正文上限(上下文护栏)
MAX_READ_CHARS = 20_000


class DriveTool(BaseTool):
    """文件库工具包"""

    name: str = "drive"

    def __init__(
            self,
            drive_service: Optional["DriveAgentPort"] = None,
            user_id: str = "",
            session_id: str = "",
    ) -> None:
        """构造函数

        Args:
            drive_service: 文件库应用服务(None 时工具返回引导错误)
            user_id: 会话归属用户
            session_id: 当前会话 ID(写入授权维度)
        """
        super().__init__()
        self._drive_service = drive_service
        self._user_id = user_id
        self._session_id = session_id

    @staticmethod
    def _entry_data(entry) -> dict:
        """节点领域模型→工具返回结构"""
        return {
            "file_id": entry.id,
            "name": entry.name,
            "parent_id": entry.parent_id,
            "entry_type": entry.entry_type,
            "size_bytes": entry.size_bytes,
            "content_kind": entry.content_kind,
            "updated_at": entry.updated_at.isoformat(),
        }

    def _unavailable(self) -> ToolResult:
        """服务未注入时的统一降级结果"""
        return ToolResult(success=False, message=pick_localized(
            "文件库服务不可用", "The drive service is unavailable", active_language(),
        ))

    @tool(
        name="list_drive_files",
        description=(
            "列出当前用户文件库中的文件夹与文件，可按父目录或收藏/共享筛选。"
            "需要查看用户资料时优先使用；返回 file_id、名称、类型与大小。"
        ),
        parameters={
            "parent_id": {
                "type": "string",
                "description": "父目录 ID；为空表示根目录",
            },
            "filter": {
                "type": "string",
                "description": "筛选范围: all(默认) / favorite / shared",
            },
        },
        required=[],
    )
    async def list_drive_files(self, parent_id: str = "", filter: str = "all") -> ToolResult:
        """列出文件库节点

        Args:
            parent_id: 父目录 ID
            filter: 筛选范围
        """
        if not self._drive_service:
            return self._unavailable()
        entry_filter = filter if filter in {"all", "favorite", "shared"} else "all"
        try:
            entries: List = await self._drive_service.list_entries(
                self._user_id,
                parent_id or None,
                entry_filter,
            )
        except Exception as e:
            logger.warning(f"Drive list failed (user [{self._user_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"文件库列表加载失败: {e}",
                f"Failed to list drive files: {e}",
                active_language(),
            ))
        return ToolResult(
            success=True,
            message=pick_localized(
                f"文件库列表加载成功, 共{len(entries)}项",
                f"Drive list loaded: {len(entries)} items",
                active_language(),
            ),
            data=[self._entry_data(entry) for entry in entries],
        )

    @tool(
        name="search_drive_files",
        description=(
            "在当前用户可见的文件库中检索文件名与正文，返回匹配文件列表。"
            "查找用户资料时优先检索，再按 file_id 读取正文。"
        ),
        parameters={
            "query": {
                "type": "string",
                "description": "检索词(关键词或短句)",
            },
            "limit": {
                "type": "integer",
                "description": "返回条数上限, 默认20, 最大100",
            },
        },
        required=["query"],
    )
    async def search_drive_files(self, query: str, limit: int = 20) -> ToolResult:
        """检索文件库

        Args:
            query: 检索词
            limit: 返回上限
        """
        if not self._drive_service:
            return self._unavailable()
        if not query or not query.strip():
            return ToolResult(success=False, message=pick_localized(
                "检索词不能为空", "Search query cannot be empty", active_language(),
            ))
        try:
            entries = await self._drive_service.search_entries(
                self._user_id, query, max(1, min(int(limit), 100)),
            )
        except Exception as e:
            logger.warning(f"Drive search failed (user [{self._user_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"文件库检索失败: {e}",
                f"Drive search failed: {e}",
                active_language(),
            ))
        return ToolResult(
            success=True,
            message=pick_localized(
                f"文件库检索成功, 命中{len(entries)}项",
                f"Drive search succeeded: {len(entries)} hits",
                active_language(),
            ),
            data=[self._entry_data(entry) for entry in entries],
        )

    @tool(
        name="read_drive_file",
        description=(
            "读取文件库中文本文件的正文；PDF/Office 文件返回抽取文本，"
            "其他二进制文件仅返回元信息。正文过长时会截断。"
        ),
        parameters={
            "file_id": {
                "type": "string",
                "description": "文件节点 ID(来自 list_drive_files/search_drive_files)",
            },
        },
        required=["file_id"],
    )
    async def read_drive_file(self, file_id: str) -> ToolResult:
        """读取文件库文件正文

        Args:
            file_id: 节点 ID
        """
        if not self._drive_service:
            return self._unavailable()
        try:
            entry, content = await self._drive_service.get_text_content(
                self._user_id, file_id,
            )
        except Exception as e:
            logger.warning(f"Drive read failed (user [{self._user_id}], file [{file_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"读取文件失败: {e}",
                f"Failed to read drive file: {e}",
                active_language(),
            ))
        text = content.text_content or ""
        truncated = len(text) > MAX_READ_CHARS
        data = self._entry_data(entry)
        data["content"] = text[:MAX_READ_CHARS]
        data["truncated"] = truncated
        if not text and entry.content_kind == "binary":
            return ToolResult(
                success=True,
                message=pick_localized(
                    "该文件为二进制文件, 仅返回元信息",
                    "Binary file: metadata returned without text content",
                    active_language(),
                ),
                data=data,
            )
        return ToolResult(
            success=True,
            message=pick_localized(
                "文件读取成功" + ("(正文已截断)" if truncated else ""),
                "Drive file loaded" + (" (content truncated)" if truncated else ""),
                active_language(),
            ),
            data=data,
        )

    @tool(
        name="create_drive_file",
        description=(
            "在文件库中新建 Markdown/HTML/TXT 文本文件；未写扩展名时按格式自动补全。"
            "创建后返回 file_id，可用于后续读取或修改。"
        ),
        parameters={
            "name": {
                "type": "string",
                "description": "文件名",
            },
            "format": {
                "type": "string",
                "description": "文件格式: markdown(默认) / html / text",
            },
            "content": {
                "type": "string",
                "description": "初始正文，默认空",
            },
            "parent_id": {
                "type": "string",
                "description": "父目录 ID；为空表示根目录",
            },
        },
        required=["name"],
    )
    async def create_drive_file(
            self,
            name: str,
            format: str = "markdown",
            content: str = "",
            parent_id: str = "",
    ) -> ToolResult:
        """新建文本文件

        Args:
            name: 文件名
            format: 文件格式
            content: 初始正文
            parent_id: 父目录 ID
        """
        if not self._drive_service:
            return self._unavailable()
        try:
            entry = await self._drive_service.create_text_file(
                self._user_id,
                name,
                format if format in {"markdown", "html", "text"} else "markdown",
                parent_id or None,
                content,
            )
        except Exception as e:
            logger.warning(f"Drive create failed (user [{self._user_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"新建文件失败: {e}",
                f"Failed to create drive file: {e}",
                active_language(),
            ))
        return ToolResult(
            success=True,
            message=pick_localized(
                f"新建文件成功: {entry.name}",
                f"Drive file created: {entry.name}",
                active_language(),
            ),
            data=self._entry_data(entry),
        )

    @tool(
        name="update_drive_file",
        description=(
            "修改文件库中文本文件的正文。必须先由用户在文件库界面授权本次会话与文件的协同写入，"
            "否则工具会拒绝修改。"
        ),
        parameters={
            "file_id": {
                "type": "string",
                "description": "文本文件节点 ID",
            },
            "content": {
                "type": "string",
                "description": "新的完整正文",
            },
        },
        required=["file_id", "content"],
    )
    async def update_drive_file(self, file_id: str, content: str) -> ToolResult:
        """修改文本文件正文

        Args:
            file_id: 节点 ID
            content: 新正文
        """
        if not self._drive_service:
            return self._unavailable()
        if not await has_agent_write_grant(self._session_id, file_id):
            return ToolResult(success=False, message=pick_localized(
                "未获得该文件的会话写入授权, 请用户在文件库界面点击“与 Agent 协同”后再试",
                "No write grant for this file in the current session; ask the user to enable "
                "agent collaboration in the drive UI first",
                active_language(),
            ))
        try:
            entry, current = await self._drive_service.get_text_content(
                self._user_id, file_id,
            )
            if entry.entry_type != "file" or entry.content_kind == "binary":
                return ToolResult(success=False, message=pick_localized(
                    "该条目不是可编辑的文本文件",
                    "This entry is not an editable text file",
                    active_language(),
                ))
            updated = await self._drive_service.save_text_content(
                self._user_id, file_id, content, current.updated_at,
            )
        except Exception as e:
            logger.warning(f"Drive update failed (user [{self._user_id}], file [{file_id}]): {e}")
            return ToolResult(success=False, message=pick_localized(
                f"修改文件失败: {e}",
                f"Failed to update drive file: {e}",
                active_language(),
            ))
        return ToolResult(
            success=True,
            message=pick_localized(
                f"文件已保存: {updated.name}",
                f"Drive file saved: {updated.name}",
                active_language(),
            ),
            data=self._entry_data(updated),
        )
