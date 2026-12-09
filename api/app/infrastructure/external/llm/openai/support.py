#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""OpenAI 兼容协议的参数拒绝特征标记。

网关拒绝 reasoning_effort / tool_choice 时的窄特征匹配，供运行时参数自愈使用。
"""

_REASONING_EFFORT_REJECT_MARKERS = ("1210", "reasoning_effort")

_TOOL_CHOICE_REJECT_MARKERS = ("tool_choice",)
