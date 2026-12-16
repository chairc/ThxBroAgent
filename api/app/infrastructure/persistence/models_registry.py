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

"""ORM 模型注册入口。

按包路径导入全部 persistence 模型模块，使所有表注册到 Base.metadata，
供 Alembic autogenerate 与迁移基线使用。
"""
import importlib
import logging
import pkgutil

import app.infrastructure.persistence as persistence_pkg

logger = logging.getLogger(__name__)


def import_all_models() -> None:
    """导入 persistence 下所有模型模块(幂等)

    仅导入包名路径包含 `.models` 的模块，避免执行仓储/服务代码。
    """
    prefix = f"{persistence_pkg.__name__}."
    for module_info in pkgutil.walk_packages(persistence_pkg.__path__, prefix):
        if ".models" not in module_info.name:
            continue
        try:
            importlib.import_module(module_info.name)
        except Exception as e:
            logger.warning(f"Failed to import ORM model {module_info.name}: {e}")
            raise
