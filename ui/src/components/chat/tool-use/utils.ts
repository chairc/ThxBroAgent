// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

import type { ToolEvent } from '@/lib/api/types'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'
import type { MessageKey, MessageParams } from '@/i18n/types'

export type ToolKind =
  | 'message'
  | 'bash'
  | 'file'
  | 'search'
  | 'deep_research'
  | 'browser'
  | 'mcp'
  | 'a2a'
  | 'knowledge'
  | 'default'

/** 工具执行状态(用于卡片右侧状态图标): 执行中 / 成功 / 失败 */
export type ToolRunStatus = 'running' | 'success' | 'failed'

/**
 * 从工具事件解析执行状态
 *
 * - calling / 流式增量输出 → 执行中
 * - called + success=false → 失败
 * - called 且未标记失败(无结果工具/旧事件) → 成功
 */
export function getToolRunStatus(tool: ToolEvent | null | undefined): ToolRunStatus | null {
  if (!tool) return null
  if (tool.status === 'calling' || tool.is_streaming) return 'running'
  if (tool.status === 'called') return tool.success === false ? 'failed' : 'success'
  return null
}

export function getArg(args: Record<string, unknown>, ...keys: string[]): string {
  if (!args || typeof args !== 'object') return ''
  for (const k of keys) {
    const v = args[k]
    if (typeof v === 'string') return v
  }
  return ''
}

export function truncate(s: string, max: number): string {
  return s.length > max ? s.slice(0, max) + '…' : s
}

/** 从工具事件中提取内容对象，非对象或数组返回 null */
export function getToolContent(tool: ToolEvent): Record<string, unknown> | null {
  const c = tool.content
  if (c && typeof c === 'object' && !Array.isArray(c)) return c as Record<string, unknown>
  return null
}

export function getToolKind(data: ToolEvent | null | undefined): ToolKind {
  if (!data) return 'default'
  const name = (data.name ?? '').toLowerCase()
  const fn = (data.function ?? '').toLowerCase()

  if (data.function === 'message_notify_user' || data.function === 'message_ask_user') {
    return 'message'
  }
  if (name === 'shell' || name.includes('bash') || fn === 'shell_execute' || fn === 'run' || fn === 'execute' || fn === 'run_command') {
    return 'bash'
  }
  if (name === 'file' || name.includes('file')) {
    return 'file'
  }
  if (name === 'mcp' || name.startsWith('mcp_')) {
    return 'mcp'
  }
  // 深度研究工具：name 或 function 含 deep_research 时归入此类
  // 注意需在 search 之前判定，避免与可能的 search_web 子串冲突
  if (name === 'deep_research' || fn === 'deep_research') {
    return 'deep_research'
  }
  // 剔除原先fn中关于search_web的包含匹配, 避免mcp工具中也存在搜索工具，识别错误
  if (fn === 'search_web' || name === 'search') {
    return 'search'
  }
  if (name === 'browser' || name.includes('browser') || fn.startsWith('browser_')) {
    return 'browser'
  }
  if (name === 'a2a' || name.includes('a2a')) {
    return 'a2a'
  }
  if (name === 'knowledge' || name.includes('knowledge')) {
    return 'knowledge'
  }
  return 'default'
}

/**
 * 移除 MCP 工具名的 mcp_ 前缀，提取可读的工具名
 *
 * MCP 工具名格式: mcp_<server>_<tool_name> (如 mcp_my-server_getDetail)
 * 移除 mcp_ 前缀后保留 server_tool_name,供前端展示具体操作。
 */
export function stripMcpPrefix(name: string): string {
  if (!name) return ''
  return name.startsWith('mcp_') ? name.slice(4) : name
}

/**
 * 根据工具 name/function 和 args 生成事件列表中的人性化提示
 */
export function getFriendlyToolLabel(data: ToolEvent | null | undefined): string {
  if (!data) return '—'
  const locale = resolveClientLocale()
  const tr = (key: MessageKey, params?: MessageParams) => translate(locale, key, params)
  const name = (data.name ?? '').toLowerCase()
  const fn = (data.function ?? '').toLowerCase()
  const args = data.args && typeof data.args === 'object' ? data.args : {}

  if (data.function === 'message_notify_user' || data.function === 'message_ask_user') {
    const text = typeof args.text === 'string' ? args.text : ''
    return text || '—'
  }

  const filepath = getArg(args, 'filepath', 'path', 'pathname')
  const dirPath = getArg(args, 'dir_path', 'directory', 'dir')
  const query = getArg(args, 'query', 'q')
  const command = getArg(args, 'command', 'cmd', 'script')
  const url = getArg(args, 'url', 'href', 'link')
  const key = getArg(args, 'key')

  if (name === 'file') {
    switch (fn) {
      case 'read_file':
        return filepath
          ? tr('chat.tool.readingFile', { path: truncate(filepath, 60) })
          : tr('chat.tool.readingFileGeneric')
      case 'write_file':
        return filepath
          ? tr('chat.tool.writingFile', { path: truncate(filepath, 60) })
          : tr('chat.tool.writingFileGeneric')
      case 'replace_in_file':
        return filepath
          ? tr('chat.tool.replacingFile', { path: truncate(filepath, 60) })
          : tr('chat.tool.replacingFileGeneric')
      case 'search_in_file':
        return filepath
          ? tr('chat.tool.searchingInFile', { path: truncate(filepath, 60) })
          : tr('chat.tool.searchingInFileGeneric')
      case 'find_files':
        return dirPath
          ? tr('chat.tool.findingFiles', { path: truncate(dirPath, 60) })
          : tr('chat.tool.findingFilesGeneric')
      case 'list_files':
        return dirPath
          ? tr('chat.tool.listingDir', { path: truncate(dirPath, 60) })
          : tr('chat.tool.listingDirGeneric')
      default:
        if (filepath) return tr('chat.tool.visitingFile', { path: truncate(filepath, 60) })
        if (dirPath) return tr('chat.tool.visitingDir', { path: truncate(dirPath, 60) })
        return tr('chat.tool.visitingFileGeneric')
    }
  }

  if (name === 'browser' || fn.startsWith('browser_')) {
    switch (fn) {
      case 'browser_view':
        return tr('chat.tool.viewingPage')
      case 'browser_navigate':
        return url
          ? tr('chat.tool.openingPage', { url: truncate(url, 80) })
          : tr('chat.tool.openingPageGeneric')
      case 'browser_restart':
        return url
          ? tr('chat.tool.restartingBrowser', { url: truncate(url, 80) })
          : tr('chat.tool.restartingBrowserGeneric')
      case 'browser_click':
        return tr('chat.tool.clicking')
      case 'browser_input':
        return tr('chat.tool.typing')
      case 'browser_move_mouse':
        return tr('chat.tool.movingMouse')
      case 'browser_press_key':
        return key ? tr('chat.tool.pressingKey', { key }) : tr('chat.tool.pressingKeyGeneric')
      case 'browser_select_option':
        return tr('chat.tool.selectingOption')
      case 'browser_scroll_up':
        return tr('chat.tool.scrollingUp')
      case 'browser_scroll_down':
        return tr('chat.tool.scrollingDown')
      case 'browser_console_exec':
        return tr('chat.tool.consoleExec')
      case 'browser_console_view':
        return tr('chat.tool.consoleView')
      default:
        return url
          ? tr('chat.tool.openingPage', { url: truncate(url, 80) })
          : tr('chat.tool.usingBrowser')
    }
  }

  if (name === 'search' || fn === 'search_web' || fn.includes('search_web')) {
    return query
      ? tr('chat.tool.searching', { query: truncate(query, 60) })
      : tr('chat.tool.searchingGeneric')
  }

  if (name === 'deep_research' || fn === 'deep_research') {
    return query
      ? tr('chat.tool.researching', { query: truncate(query, 60) })
      : tr('chat.tool.researchingGeneric')
  }

  if (name === 'shell') {
    switch (fn) {
      case 'shell_execute':
        return command
          ? tr('chat.tool.executingCommand', { command: truncate(command, 60) })
          : tr('chat.tool.executingCommandGeneric')
      case 'shell_read_output':
        return tr('chat.tool.viewingCommandOutput')
      case 'shell_wait':
        return tr('chat.tool.waitingForCommand')
      case 'shell_write_input':
        return tr('chat.tool.commandInput')
      case 'shell_kill_process':
        return tr('chat.tool.killingProcess')
      default:
        return command
          ? tr('chat.tool.executingCommand', { command: truncate(command, 60) })
          : tr('chat.tool.executingCommandGeneric')
    }
  }

  if (name.includes('bash') || fn === 'run' || fn === 'execute' || fn === 'run_command') {
    const cmd = command || (typeof args.input === 'string' ? args.input : '')
    return cmd
      ? tr('chat.tool.executingCommand', { command: truncate(cmd, 60) })
      : tr('chat.tool.executingCommandGeneric')
  }

  if (name === 'a2a') {
    switch (fn) {
      case 'get_remote_agent_cards':
        return tr('chat.tool.fetchingAgents')
      case 'call_remote_agent':
        return query
          ? tr('chat.tool.callingAgent', { query: truncate(query, 40) })
          : tr('chat.tool.callingAgentGeneric')
      case 'delegate_remote_agents': {
        // 批量委派: tasks 数组长度决定并行规模
        const tasks = Array.isArray(args.tasks) ? args.tasks : []
        return tasks.length > 0
          ? tr('chat.tool.delegatingAgents', { count: tasks.length })
          : tr('chat.tool.delegatingAgentsGeneric')
      }
      default:
        return tr('chat.tool.callingAgentShort')
    }
  }

  if (name === 'knowledge') {
    switch (fn) {
      case 'search_knowledge_base':
        return query
          ? tr('chat.tool.searchingKb', { query: truncate(query, 40) })
          : tr('chat.tool.searchingKbGeneric')
      case 'list_knowledge_bases':
        return tr('chat.tool.listingKb')
      default:
        return tr('chat.tool.visitingKb')
    }
  }

  if (name === 'mcp' || name.startsWith('mcp_')) {
    // 桥接工具(懒加载模式)优先匹配: mcp_tool_search / mcp_tool_describe / mcp_tool_call
    if (fn === 'mcp_tool_search') {
      return query
        ? tr('chat.tool.searchingMcp', { query: truncate(query, 40) })
        : tr('chat.tool.searchingMcpGeneric')
    }
    if (fn === 'mcp_tool_describe') {
      const descName = getArg(args, 'name')
      return descName
        ? tr('chat.tool.mcpToolDetail', { name: truncate(stripMcpPrefix(descName), 40) })
        : tr('chat.tool.mcpToolDetailGeneric')
    }
    if (fn === 'mcp_tool_call') {
      const callName = getArg(args, 'name')
      const displayName = callName ? stripMcpPrefix(callName) : ''
      return displayName
        ? tr('chat.tool.mcpCall', { name: truncate(displayName, 40) })
        : tr('chat.tool.mcpCallGeneric')
    }
    // 搜索类 MCP 工具(search_web 等)
    if (fn.includes('search_web') || fn.includes('search')) {
      return query
        ? tr('chat.tool.searching', { query: truncate(query, 60) })
        : tr('chat.tool.searchingGeneric')
    }
    // 直接 MCP 工具调用(非懒加载模式): 使用原始 function 名保留大小写
    const directName = stripMcpPrefix(data.function ?? '')
    return directName
      ? tr('chat.tool.mcpCall', { name: truncate(directName, 40) })
      : tr('chat.tool.mcpCallGeneric')
  }

  return tr('chat.tool.generic')
}
