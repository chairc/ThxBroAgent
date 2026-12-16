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

"""Account cleanup persistence port.

Coordinates atomic claiming of due accounts and permanent removal of all
personal rows. Implementations own the concrete table order so application
services do not depend on persistence details.
"""
from datetime import datetime
from typing import List, Optional, Protocol, Tuple


class DeletedSessionAssets(Protocol):
    """为账号到期清理保留已删除会话的文件编号"""

    async def remember(self, user_id: str, file_ids: set[str]) -> None:
        """幂等登记文件编号"""
        ...

    async def load(self, user_id: str) -> set[str]:
        """获取待复核的编号"""
        ...

    async def forget(self, user_id: str) -> None:
        """清理已注销账号的索引"""
        ...


class AccountCleanupRepository(Protocol):
    """Persist cleanup leases and purge personal data."""

    async def claim_due_user(
        self, now: datetime, lease_seconds: int, max_attempts: int,
    ) -> Optional[str]:
        """Atomically lease one account whose grace period has ended.

        Args:
            now: Current time
            lease_seconds: Claim validity duration
            max_attempts: Accounts at or above this attempt count are skipped

        Returns:
            User ID when a claim succeeds; None when nothing is due
        """
        ...

    async def collect_file_assets(
        self, user_id: str, archived_ids: Optional[set[str]] = None,
    ) -> List[Tuple[str, str]]:
        """Collect (file_id, object_key) pairs referenced by the user's sessions.

        Args:
            user_id: User ID
            archived_ids: 已删除会话的候选文件编号
        """
        ...

    async def purge_user(self, user_id: str, file_ids: List[str]) -> None:
        """Delete personal rows for the user in dependency order.

        Args:
            user_id: User ID
            file_ids: File metadata rows to delete after object removal
        """
        ...

    async def release_claim(self, user_id: str) -> None:
        """结束当前处理，经过冷却后允许其他工作进程重试

        Args:
            user_id: User ID
        """
        ...

    async def cancel_pending_messages(self, user_id: str) -> int:
        """Cancel queued/claimed messages so a frozen account cannot start new runs.

        Args:
            user_id: User ID

        Returns:
            Number of cancelled queue rows
        """
        ...
