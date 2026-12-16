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

"""文件配置仓储实现。

从 config.yaml 读取运行时配置（模型配置已在数据库模型目录），支持签名与热更新检测。
"""
import hashlib
import logging
from pathlib import Path
from typing import Dict, Optional

import yaml
from filelock import FileLock

from app.domain.errors import ServerRequestsError
from app.domain.app_config.models.app_config import AppConfig, AgentConfig, MCPConfig, A2AConfig, SearchConfig
from app.domain.app_config.repositories.app_config_repository import AppConfigRepository
from app.core.system_settings import apply_app_config_overrides, config_override_paths

logger = logging.getLogger(__name__)

# 用于区分"字段不存在"与"字段值为None"
_MISSING = object()


class FileAppConfigRepository(AppConfigRepository):
    """基于本地文件的App配置数据仓库"""

    def __init__(self, config_path: str) -> None:
        """构造函数，完成文件配置仓库的相关信息初始化

        Args:
            config_path: 配置文件路径(相对当前工作目录)
        """
        # 1.获取当前项目的根目录
        root_dir = Path.cwd()

        # 2.拼接配置文件路径并校验基础信息
        self._config_path = root_dir.joinpath(root_dir, config_path)
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_file = self._config_path.with_suffix(".lock")  # 文件锁

    @staticmethod
    def _resolve_field_path(root: Dict, field_path: str, default=None):
        """按点分路径读取嵌套字典字段(如"agent_config.max_iterations"),任一层缺失返回default"""
        node = root
        for part in field_path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    @staticmethod
    def _set_field_path(root: Dict, field_path: str, value) -> bool:
        """按点分路径写入嵌套字典字段;中间层缺失时跳过"""
        parts = field_path.split(".")
        node = root
        for part in parts[:-1]:
            node = node.get(part) if isinstance(node, dict) else None
            if node is None:
                return False
        if not isinstance(node, dict):
            return False
        node[parts[-1]] = value
        return True

    @staticmethod
    def _delete_field_path(root: Dict, field_path: str) -> bool:
        """按点分路径删除嵌套字典字段;路径不存在返回False"""
        parts = field_path.split(".")
        node = root
        for part in parts[:-1]:
            node = node.get(part) if isinstance(node, dict) else None
            if not isinstance(node, dict):
                return False
        if isinstance(node, dict) and parts[-1] in node:
            del node[parts[-1]]
            return True
        return False

    def _protect_db_overrides_in_dump(self, data_to_dump: Dict) -> None:
        """将数据库覆盖项还原为文件原值/移除(写保护,必须在FileLock内调用)

        配置优先级为 DB > config.yaml > 代码默认值, load()会把DB值合并进内存配置;
        管理端保存其他配置时若把合并结果全量回写, DB值会污染git跟踪的config.yaml。
        处理规则: 文件存在该路径 → 还原文件原值; 文件不存在 → 从待写入数据中移除。
        """
        self._protect_overrides_in_dump(data_to_dump, set(config_override_paths()), remove_missing=True)

    def _protect_overrides_in_dump(
            self, data_to_dump: Dict, field_paths: set, remove_missing: bool
    ) -> None:
        """按给定点分路径将待写入数据还原为文件原值/移除(锁内调用)

        Args:
            field_paths: 需写保护的字段路径
            remove_missing: 文件中原路径不存在时的处理方式
                - True(DB覆盖项): 直接从待写入数据移除,避免凭空写入config.yaml
        """
        if not field_paths:
            return
        try:
            with open(self._config_path, "r", encoding="utf-8") as f:
                raw_data = yaml.safe_load(f) or {}
        except OSError:
            raw_data = {}
        for field_path in field_paths:
            original = self._resolve_field_path(raw_data, field_path, default=_MISSING)
            if original is _MISSING and remove_missing:
                if self._delete_field_path(data_to_dump, field_path):
                    logger.info(f"config field {field_path} overridden by DB, write-protected and removed on save")
                continue
            if self._set_field_path(data_to_dump, field_path, original):
                logger.info(f"config field {field_path} managed by DB, write-protected and restored on save")

    def _create_default_app_config_if_not_exists(self):
        """如果配置文件不存在，则使用默认配置并写入到本地文件

        首次落盘的是一份完整默认配置(代码默认值, 不含DB覆盖项), 因此不走
        save() 的写保护逻辑: 否则DB覆盖项对应的字段会被"移除", 导致新建的
        config.yaml 缺失默认字段。
        """
        if not self._config_path.exists():
            default_app_config = AppConfig(
                agent_config=AgentConfig(),
                mcp_config=MCPConfig(),
                a2a_config=A2AConfig(),
                search_config=SearchConfig(),
            )
            lock = FileLock(self._lock_file, timeout=5)
            with lock:
                with open(self._config_path, "w", encoding="utf-8") as f:
                    yaml.dump(
                        default_app_config.model_dump(mode="json"),
                        f,
                        allow_unicode=True,
                        sort_keys=False,
                    )

    def signature(self) -> str:
        """计算配置文件内容签名(SHA-256),供配置变更检测(热更新)使用

        供依赖注入层比对配置是否变更,决定是否重建AgentService等重资源单例。
        文件不存在或读取失败时返回空串,由调用方按"签名一致"处理(保守不重建)。
        """
        try:
            with open(self._config_path, "rb") as f:
                return hashlib.sha256(f.read()).hexdigest()
        except OSError as e:
            logger.warning(f"Failed to read app config file signature: {str(e)}")
            return ""

    def load(self) -> Optional[AppConfig]:
        """从本地yaml文件中加载应用配置"""
        # 1.创建默认配置确保文件存在
        self._create_default_app_config_if_not_exists()

        try:
            # 2.打开配置文件并加载为AppConfig
            with open(self._config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                app_config = AppConfig.model_validate(data) if data else None

            # 3.应用数据库覆盖项(DB > config.yaml > 代码默认值)
            if app_config is not None:
                app_config = apply_app_config_overrides(app_config)
            return app_config
        except Exception as e:
            logger.error(f"Failed to read app config: {str(e)}")
            raise ServerRequestsError("读取应用配置失败，请稍后尝试")

    def save(self, app_config: AppConfig) -> None:
        """保存运行时配置

        Args:
            app_config: 参数
        """
        # 1.写入之前先上锁
        lock = FileLock(self._lock_file, timeout=5)

        try:
            with lock:
                # 2.将app_config转换成json
                data_to_dump = app_config.model_dump(mode="json")

                # 3.被数据库覆盖的字段写保护(DB值不回写git跟踪的config.yaml)
                self._protect_db_overrides_in_dump(data_to_dump)

                # 4.打开yaml文件并写入
                with open(self._config_path, "w", encoding="utf-8") as f:
                    yaml.dump(data_to_dump, f, allow_unicode=True, sort_keys=False)
        except TimeoutError:
            logger.error("Failed to acquire config file lock")
            raise ServerRequestsError("写入配置文件失败，请稍后尝试")
