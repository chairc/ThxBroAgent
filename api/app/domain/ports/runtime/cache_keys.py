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

"""用户工具配置缓存的共享键与 TTL

写入侧(应用层)与失效侧(基础设施适配器)共用同一事实源，避免两侧约定漂移。
"""

# 缓存Key前缀: user_tool_config:{user_id}
USER_TOOL_CONFIG_KEY_PREFIX = "user_tool_config"
# 缓存TTL(秒): 失效失败的最终一致兜底窗口
USER_TOOL_CONFIG_TTL = 300
