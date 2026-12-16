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

"""OpenAI 兼容协议的参数拒绝特征标记。

网关拒绝 reasoning_effort / tool_choice 时的窄特征匹配，供运行时参数自愈使用。
"""

_REASONING_EFFORT_REJECT_MARKERS = ("1210", "reasoning_effort")

_TOOL_CHOICE_REJECT_MARKERS = ("tool_choice",)
