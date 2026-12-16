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

"""用户第三方绑定仓储端口。

抽象绑定的命中查询、用户维度列表、写入与解绑。
"""
from typing import List, Optional, Protocol

from app.domain.identity.models.third_party import UserIdentity


class UserIdentityRepository(Protocol):
    """用户第三方绑定仓库协议"""

    async def get_by_id(self, identity_id: str) -> Optional[UserIdentity]:
        """按主键查询绑定

        Args:
            identity_id: 绑定主键
        """
        ...

    async def get_by_subject(
            self, provider_code: str, subject_type: str, subject: str,
    ) -> Optional[UserIdentity]:
        """按平台主体唯一键查询绑定

        Args:
            provider_code: 平台标识
            subject_type: 主体类型
            subject: 平台主体
        """
        ...

    async def get_by_user_and_provider(
            self, user_id: str, provider_code: str,
    ) -> Optional[UserIdentity]:
        """查询用户在某平台的绑定

        Args:
            user_id: 用户 ID
            provider_code: 平台标识
        """
        ...

    async def list_by_user(self, user_id: str) -> List[UserIdentity]:
        """查询用户的全部绑定，按绑定时间升序

        Args:
            user_id: 用户 ID
        """
        ...

    async def save(self, identity: UserIdentity) -> None:
        """新建或更新绑定

        Args:
            identity: 绑定关系
        """
        ...

    async def delete(self, identity_id: str) -> None:
        """按主键删除绑定

        Args:
            identity_id: 绑定主键
        """
        ...

    async def count_by_user(self, user_id: str) -> int:
        """统计用户的第三方绑定数量

        Args:
            user_id: 用户 ID
        """
        ...

    async def count_by_provider(self, provider_code: str) -> int:
        """统计某平台的全部绑定数量

        Args:
            provider_code: 平台标识
        """
        ...
