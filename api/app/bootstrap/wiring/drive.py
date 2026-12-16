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

"""文件库服务装配。

组合根职责：只负责对象构造，不含业务规则。
"""
import logging

from fastapi import Depends

from app.application.drive.service import DriveService
from app.domain.ports.storage.file_storage import FileStorage
from app.infrastructure.external.file_storage.factory import get_file_storage
from app.infrastructure.storage.postgres import get_uow

logger = logging.getLogger(__name__)


def get_drive_service(
        file_storage: FileStorage = Depends(get_file_storage),
) -> DriveService:
    """获取文件库服务(仅操作当前登录用户自身文件库)

    Args:
        file_storage: 对象存储适配器
    """
    return DriveService(uow_factory=get_uow, file_storage=file_storage)
