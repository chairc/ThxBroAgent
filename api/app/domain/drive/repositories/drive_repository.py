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

"""文件库仓储端口。

定义文件库树、正文、共享、外链、收藏与配额用量的持久化边界。
实现位于 infrastructure/persistence/drive，由组合根注入。
"""
from typing import List, Optional, Protocol, Tuple

from app.domain.drive.models.drive import (
    DriveContent,
    DriveEntry,
    DriveQuota,
    DriveShare,
    DriveShareLink,
    DriveUsage,
)


class DriveRepository(Protocol):
    """文件库仓储协议"""

    # ==================== 树节点 ====================

    async def save_entry(self, entry: DriveEntry) -> None:
        """保存或更新树节点

        Args:
            entry: 树节点
        """
        ...

    async def get_entry(self, entry_id: str) -> Optional[DriveEntry]:
        """按 ID 查询树节点

        Args:
            entry_id: 节点 ID
        """
        ...

    async def list_entries(
            self,
            owner_id: str,
            parent_id: Optional[str],
    ) -> List[DriveEntry]:
        """列出指定父目录下的节点

        Args:
            owner_id: 归属用户
            parent_id: 父目录 ID(null=根目录)
        """
        ...

    async def list_favorite_entries(self, user_id: str) -> List[DriveEntry]:
        """列出用户收藏的节点

        Args:
            user_id: 用户 ID
        """
        ...

    async def list_shared_entries(self, user_id: str) -> List[DriveEntry]:
        """列出共享给用户的节点(含共享文件夹的后代)

        Args:
            user_id: 用户 ID
        """
        ...

    async def search_entries(
            self,
            user_id: str,
            query_text: str,
            query_tokens: str,
            limit: int,
    ) -> List[DriveEntry]:
        """按权限范围检索节点名称与正文

        Args:
            user_id: 用户 ID
            query_text: 名称模糊匹配文本
            query_tokens: 正文 FTS 词元(空串=仅匹配名称)
            limit: 返回上限
        """
        ...

    async def find_child_by_name(
            self,
            owner_id: str,
            parent_id: Optional[str],
            name: str,
            exclude_id: str = "",
    ) -> Optional[DriveEntry]:
        """按同级名称查询节点(重名校验)

        Args:
            owner_id: 归属用户
            parent_id: 父目录 ID
            name: 节点名称
            exclude_id: 排除的节点 ID(更新时排除自身)
        """
        ...

    async def delete_entry(self, entry_id: str) -> None:
        """删除节点(数据库级联删除子树与关联记录)

        Args:
            entry_id: 节点 ID
        """
        ...

    async def list_ancestor_ids(self, entry_id: str) -> List[str]:
        """查询节点的祖先链(不含自身，由近到远)

        Args:
            entry_id: 节点 ID
        """
        ...

    async def list_descendant_ids(self, entry_id: str) -> List[str]:
        """查询节点的全部后代(不含自身)

        Args:
            entry_id: 节点 ID
        """
        ...

    async def list_file_ids(self, entry_id: str) -> List[str]:
        """查询节点及其后代关联的文件 ID(删除时清理对象用)

        Args:
            entry_id: 节点 ID
        """
        ...

    async def sum_subtree_bytes(self, entry_id: str) -> int:
        """统计节点及其后代的占用字节(删除时扣减配额用)

        Args:
            entry_id: 节点 ID
        """
        ...

    async def set_export_file_id(self, entry_id: str, file_id: Optional[str]) -> None:
        """仅更新文本节点的导出文件指针(不改变 updated_at)

        Args:
            entry_id: 节点 ID
            file_id: 导出文件 ID(null=清除)
        """
        ...

    # ==================== 正文 ====================

    async def save_content(self, content: DriveContent, vector_text: str = "") -> None:
        """保存文本正文并重建全文检索向量

        Args:
            content: 文本正文
            vector_text: 以空格分隔的检索词元(空串表示清空索引)
        """
        ...

    async def get_content(self, entry_id: str) -> Optional[DriveContent]:
        """读取文本正文

        Args:
            entry_id: 节点 ID
        """
        ...

    # ==================== 站内共享 ====================

    async def save_share(self, share: DriveShare) -> None:
        """保存或更新站内共享

        Args:
            share: 共享记录
        """
        ...

    async def get_share(
            self, entry_id: str, grantee_user_id: str,
    ) -> Optional[DriveShare]:
        """查询指定用户的直接共享

        Args:
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
        """
        ...

    async def list_shares(self, entry_id: str) -> List[DriveShare]:
        """列出节点的全部直接共享

        Args:
            entry_id: 节点 ID
        """
        ...

    async def delete_share(self, entry_id: str, grantee_user_id: str) -> None:
        """删除站内共享

        Args:
            entry_id: 节点 ID
            grantee_user_id: 被授权用户
        """
        ...

    async def get_inherited_permission(
            self, entry_id: str, user_id: str,
    ) -> Optional[str]:
        """查询用户从祖先文件夹继承的最高权限

        Args:
            entry_id: 节点 ID
            user_id: 当前用户
        """
        ...

    # ==================== 外链 ====================

    async def save_share_link(self, link: DriveShareLink) -> None:
        """保存或更新外链

        Args:
            link: 外链记录
        """
        ...

    async def get_share_link_by_token(self, token: str) -> Optional[DriveShareLink]:
        """按令牌查询外链

        Args:
            token: 外链令牌
        """
        ...

    async def get_share_link(self, link_id: str) -> Optional[DriveShareLink]:
        """按 ID 查询外链

        Args:
            link_id: 外链 ID
        """
        ...

    async def list_share_links(self, entry_id: str) -> List[DriveShareLink]:
        """列出节点的全部外链

        Args:
            entry_id: 节点 ID
        """
        ...

    async def revoke_share_link(self, link_id: str) -> None:
        """撤销外链

        Args:
            link_id: 外链 ID
        """
        ...

    # ==================== 收藏 ====================

    async def set_favorite(self, user_id: str, entry_id: str, favorite: bool) -> None:
        """设置或取消收藏

        Args:
            user_id: 用户 ID
            entry_id: 节点 ID
            favorite: True=收藏，False=取消
        """
        ...

    async def list_favorite_ids(self, user_id: str) -> List[str]:
        """列出用户收藏的节点 ID

        Args:
            user_id: 用户 ID
        """
        ...

    # ==================== 用量与配额 ====================

    async def get_usage(self, user_id: str) -> DriveUsage:
        """读取用户用量(不存在时返回 0)

        Args:
            user_id: 用户 ID
        """
        ...

    async def get_usage_for_update(self, user_id: str) -> DriveUsage:
        """加行锁读取用户用量(配额校验用)

        Args:
            user_id: 用户 ID
        """
        ...

    async def add_usage(self, user_id: str, delta_bytes: int) -> None:
        """原子累加用户用量(下限为 0)

        Args:
            user_id: 用户 ID
            delta_bytes: 增量字节(可为负)
        """
        ...

    async def recompute_usage(
            self, user_id: str, extra_bytes: int = 0,
    ) -> DriveUsage:
        """按文件库节点重算用量

        Args:
            user_id: 用户 ID
            extra_bytes: 额外计入的字节数(知识库原文)
        """
        ...

    async def get_quota(self, user_id: str) -> Optional[DriveQuota]:
        """读取单用户配额覆盖值

        Args:
            user_id: 用户 ID
        """
        ...

    async def set_quota(
            self, user_id: str, quota_bytes: int, updated_by: str,
    ) -> DriveQuota:
        """写入单用户配额覆盖值

        Args:
            user_id: 用户 ID
            quota_bytes: 配额字节(0=不限)
            updated_by: 修改人
        """
        ...

    async def sum_entry_sizes(self, owner_id: str) -> Tuple[int, int]:
        """统计用户文件库的文件数与总字节

        Args:
            owner_id: 归属用户

        Returns:
            (文件数, 总字节)
        """
        ...
