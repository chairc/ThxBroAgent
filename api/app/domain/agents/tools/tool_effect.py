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

"""Q3工具治理: 工具调用效果分级(read/write/dangerous)

供审批门禁与审计留痕判定副作用等级:
- read: 纯只读查询,无副作用,不审计不拦截
- write: 产生副作用但属任务常规操作(文件写入/记忆保存等),enforce模式仅审计
- dangerous: 高危操作(任意代码执行/本地主机动作/破坏性控制),enforce模式
  需用户逐次批准后才放行

分级优先级: 配置外置覆盖(ops按业务调整) > 内置映射 > 未知工具保守按write
(未知MCP业务工具多为查询或常规业务写,默认dangerous会阻断正常任务流,
 默认read则漏审计,write为审计可见且不打断的折中)。
"""
from enum import Enum
from typing import Dict, Optional


class ToolEffect(str, Enum):
    """工具调用效果等级"""
    READ = "read"        # 只读
    WRITE = "write"      # 常规写副作用
    DANGEROUS = "dangerous"  # 高危(需逐次审批)


# 高危工具内置清单: 任意代码执行/用户本地主机动作/破坏性控制
# 沙箱内shell与用户本机local_*系动作均可造成不可逆影响,须用户逐次批准
_DANGEROUS_TOOLS = frozenset({
    "shell_execute",          # 沙箱任意命令执行
    "shell_write_input",      # 向运行中进程写stdin(可应答sudo等敏感提示)
    "shell_kill_process",     # 强杀运行中进程
    "task_cancel",            # 取消后台任务
    "browser_console_exec",   # 浏览器页面内执行JS(可触发页面写操作)
    "local_shell_execute",    # 用户本机任意命令执行
    "local_write_file",       # 写用户本机文件
    "local_open_app",         # 打开用户本机应用
    "local_open_file",        # 打开用户本机文件(系统默认程序)
    "local_upload_file",      # 上传用户本机文件(外发通道)
})

# 常规写副作用工具内置清单(任务交付核心链路,enforce模式仅审计不拦截)
_WRITE_TOOLS = frozenset({
    "write_file",
    "replace_in_file",
    "memory_save",        # 用户长期记忆写入
    "skill_save",         # 技能沉淀写入
    "call_remote_agent",  # A2A远端智能体调用(远端副作用不可预知,按写审计)
    "delegate_remote_agents",
    "create_drive_file",
    "update_drive_file",
})

# 只读工具内置清单(显式声明避免误落入默认write;未列出的已知查询工具
# 走默认write仅多一条审计记录,不影响拦截语义)
_READ_TOOLS = frozenset({
    "search_web", "deep_research", "search_knowledge_base", "list_knowledge_bases",
    "search_sessions", "recall_tool_result", "search_in_file", "find_files",
    "read_file", "view_image", "list_skills", "match_skills", "get_skill_guide",
    "memory_search", "get_remote_agent_cards", "task_wait",
    "shell_read_output", "shell_wait_process",
    "browser_view", "browser_navigate", "browser_restart", "browser_click",
    "browser_input", "browser_respond_dialog", "browser_move_mouse",
    "browser_press_key", "browser_select_option", "browser_scroll_up",
    "browser_scroll_down", "browser_scroll_to_text", "browser_scroll_to_top",
    "browser_console_view", "browser_wait", "browser_wait_for",
    "browser_network_requests",
    "message_ask_user", "message_notify_user",
    "local_list_dir", "local_read_file", "local_file_search",
    "list_drive_files", "search_drive_files", "read_drive_file",
})

# 内置名→等级映射(初始化一次)
_BUILTIN_EFFECTS: Dict[str, ToolEffect] = {
    **{name: ToolEffect.DANGEROUS for name in _DANGEROUS_TOOLS},
    **{name: ToolEffect.WRITE for name in _WRITE_TOOLS},
    **{name: ToolEffect.READ for name in _READ_TOOLS},
}

# 未知工具默认等级(保守审计可见,不误伤任务流)
DEFAULT_TOOL_EFFECT = ToolEffect.WRITE


def classify_tool_effect(
    tool_name: str,
    overrides: Optional[Dict[str, str]] = None,
) -> ToolEffect:
    """判定工具调用的效果等级

    Args:
        tool_name: LLM调用的函数名(如shell_execute/write_file)
        overrides: 配置外置覆盖映射(函数名→effect字符串),非法值忽略走内置
    """
    if overrides:
        raw = overrides.get(tool_name)
        if raw:
            try:
                return ToolEffect(str(raw).lower())
            except ValueError:
                pass  # 非法配置值忽略,防配置错误打断工具链路
    return _BUILTIN_EFFECTS.get(tool_name, DEFAULT_TOOL_EFFECT)
