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

"""技能中心访问异常定义。

独立为叶子模块供服务门面与写入/提炼 Mixin 共同引用，原 service 模块继续再导出。
"""


class SkillAccessError(Exception):
    """技能不存在或无权访问"""


class SkillForbiddenError(SkillAccessError):
    """技能存在但当前用户无权执行该操作（接口层映射为 403）"""
