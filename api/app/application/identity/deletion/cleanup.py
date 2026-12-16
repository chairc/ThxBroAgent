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

"""Due-account physical cleanup worker.

The worker leases one due account at a time from the database, removes its
object-storage files first, then purges personal rows in a single transaction.
Failures enter a lease-length cooldown before the next bounded retry.
"""
import logging
from datetime import datetime
from typing import Callable, Dict, Optional

from app.domain.ports.storage.file_storage import FileStorage
from app.domain.identity.repositories.account_cleanup_repository import DeletedSessionAssets
from app.domain.ports.storage.uow import IUnitOfWork

logger = logging.getLogger(__name__)

_LEASE_SECONDS = 600
_MAX_ATTEMPTS = 5
_BATCH_LIMIT = 20


class AccountCleanupService:
    """Permanently remove accounts whose grace period has ended."""

    def __init__(
        self,
        uow_factory: Callable[[], IUnitOfWork],
        storage_factory: Callable[[], Optional[FileStorage]],
        deleted_assets: Optional[DeletedSessionAssets] = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._storage_factory = storage_factory
        self._deleted_assets = deleted_assets

    async def run_once(self) -> Dict[str, int]:
        """Process due accounts in bounded batches.

        Returns:
            Aggregate counters only; never includes user identifiers
        """
        cleaned = 0
        failed = 0
        for _ in range(_BATCH_LIMIT):
            user_id = await self._claim()
            if not user_id:
                break
            try:
                await self._cleanup(user_id)
                cleaned += 1
            except Exception as e:
                failed += 1
                logger.warning("account cleanup attempt failed: %s", e)
                try:
                    async with self._uow_factory() as uow:
                        await uow.account_cleanup.release_claim(user_id)
                except Exception as release_error:
                    logger.error("account cleanup lease release failed: %s", release_error)
        if cleaned or failed:
            logger.info("account cleanup batch finished: cleaned=%s failed=%s", cleaned, failed)
        return {"cleaned": cleaned, "failed": failed}

    async def _claim(self) -> Optional[str]:
        """Lease one due account."""
        async with self._uow_factory() as uow:
            return await uow.account_cleanup.claim_due_user(
                datetime.now(), _LEASE_SECONDS, _MAX_ATTEMPTS,
            )

    async def _cleanup(self, user_id: str) -> None:
        """Delete object-storage files, then purge personal rows."""
        archived = await self._deleted_assets.load(user_id) if self._deleted_assets else set()
        async with self._uow_factory() as uow:
            assets = await uow.account_cleanup.collect_file_assets(user_id, archived)
        file_ids = [file_id for file_id, _ in assets]
        keys = [key for _, key in assets if key]

        if keys:
            storage = self._storage_factory()
            if storage is None:
                raise RuntimeError("object storage is unavailable")
            for key in keys:
                await storage.delete_object(key)

        async with self._uow_factory() as uow:
            await uow.account_cleanup.purge_user(user_id, file_ids)
        if archived and self._deleted_assets:
            async with self._uow_factory() as uow:
                if await uow.user.get_by_id(user_id) is not None:
                    raise RuntimeError("Account purge did not commit")
            await self._deleted_assets.forget(user_id)
