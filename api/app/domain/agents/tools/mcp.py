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

"""MCP 客户端管理与工具（兼容门面）。

保留历史导入路径与符号再导出；连接生命周期、调用、提示异步回退与
共享常量辅助分别位于 `mcp_runtime/` 子包（`helpers.py`、
`client_manager.py`、`tool.py` 等模块）。
"""
from app.domain.agents.tools.mcp_runtime.client_manager import (  # noqa: F401
    MCPClientManager,
)
from app.domain.agents.tools.mcp_runtime.tool import MCPTool  # noqa: F401

from app.domain.agents.tools.mcp_runtime.helpers import _MCP_CONNECT_TIMEOUT  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_HEALTH_CHECK_TIMEOUT  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_PRECHECK_TIMEOUT  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import MCP_HEALTH_CAUSE_NONE  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import MCP_HEALTH_CAUSE_AUTH  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import MCP_HEALTH_CAUSE_UNREACHABLE  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import MCP_HEALTH_CAUSE_HANDSHAKE  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import MCP_HEALTH_CAUSE_ZERO_TOOLS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import MCP_HEALTH_CAUSE_UNKNOWN  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_INIT_TIMEOUT  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_LIST_TOOLS_TIMEOUT  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_INVOKE_TIMEOUT  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_SYNC_TIMEOUT_AUTO_ASYNC  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MAX_TOOL_RESPONSE_LENGTH  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _AUTH_EXPIRED_MARKERS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _AUTH_EXPIRED_TEXT_MAX_LEN  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_ERR_TAG_RE  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import MCP_ERROR_AUTH_EXPIRED  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _extract_structured_error_code  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _is_auth_expired_response  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _RECONNECT_COOLDOWN_SECONDS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _server_tool_prefix  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _is_auth_expired_text  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _truncate_tool_response  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _append_hint_to_result  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _QUERY_TOOL_KEYWORDS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _NON_QUERY_TOOL_KEYWORDS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _PENDING_STATE_KEYWORDS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _BACKOFF_SECONDS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _PARAM_BACKOFF_THRESHOLD  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _TOOL_BACKOFF_THRESHOLD  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MAX_POLL_THRESHOLD  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_POLL_BACKOFF_SECONDS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _MCP_POLL_MAX_ATTEMPTS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _is_query_tool  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _extract_result_text  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _contains_pending_state  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import build_openai_tool_schemas  # noqa: F401
from app.domain.agents.tools.mcp_runtime.helpers import _build_backoff_hint  # noqa: F401
from app.domain.agents.tools.mcp_runtime.tool import _PENDING_TOOLS_WAIT_SECONDS  # noqa: F401
from app.domain.agents.tools.mcp_runtime.tool import _PENDING_TOOLS_WAIT_BUDGET_SECONDS  # noqa: F401
