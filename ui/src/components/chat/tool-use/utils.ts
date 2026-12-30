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

/** 消息通知类工具 function 名（保持大小写敏感匹配） */
const MESSAGE_FUNCTIONS = new Set(['message_notify_user', 'message_ask_user'])

function isMessageFunction(fn: string | null | undefined): boolean {
  return fn != null && MESSAGE_FUNCTIONS.has(fn)
}

/** 工具类型匹配规则 */
type ToolKindRule = {
  /** 命中的工具类型 */
  kind: ToolKind
  /** name 完全匹配集合 */
  names?: readonly string[]
  /** name 子串匹配集合 */
  nameIncludes?: readonly string[]
  /** name 前缀匹配集合 */
  namePrefixes?: readonly string[]
  /** function 完全匹配集合 */
  functions?: readonly string[]
  /** function 前缀匹配集合 */
  functionPrefixes?: readonly string[]
}

/** 工具类型规则表，顺序即判定优先级 */
const TOOL_KIND_RULES: readonly ToolKindRule[] = [
  {
    kind: 'bash',
    names: ['shell'],
    nameIncludes: ['bash'],
    functions: ['shell_execute', 'run', 'execute', 'run_command'],
  },
  { kind: 'file', nameIncludes: ['file'] },
  { kind: 'mcp', names: ['mcp'], namePrefixes: ['mcp_'] },
  // 深度研究工具需在 search 之前判定，避免与 search_web 子串冲突
  { kind: 'deep_research', names: ['deep_research'], functions: ['deep_research'] },
  // 不做 search_web 包含匹配，避免 mcp 工具中的搜索工具被误识别
  { kind: 'search', names: ['search'], functions: ['search_web'] },
  { kind: 'browser', nameIncludes: ['browser'], functionPrefixes: ['browser_'] },
  { kind: 'a2a', nameIncludes: ['a2a'] },
  { kind: 'knowledge', nameIncludes: ['knowledge'] },
]

function matchesToolKindRule(rule: ToolKindRule, name: string, fn: string): boolean {
  return (
    (rule.names?.includes(name) ?? false)
    || (rule.nameIncludes?.some((part) => name.includes(part)) ?? false)
    || (rule.namePrefixes?.some((prefix) => name.startsWith(prefix)) ?? false)
    || (rule.functions?.includes(fn) ?? false)
    || (rule.functionPrefixes?.some((prefix) => fn.startsWith(prefix)) ?? false)
  )
}

export function getToolKind(data: ToolEvent | null | undefined): ToolKind {
  if (!data) return 'default'
  if (isMessageFunction(data.function)) return 'message'
  const name = (data.name ?? '').toLowerCase()
  const fn = (data.function ?? '').toLowerCase()
  const rule = TOOL_KIND_RULES.find((item) => matchesToolKindRule(item, name, fn))
  return rule?.kind ?? 'default'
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

/** 文案翻译函数 */
type Translator = (key: MessageKey, params?: MessageParams) => string

/** 生成工具文案时按域共享的上下文 */
type LabelContext = {
  /** 小写工具 name */
  name: string
  /** 小写工具 function */
  fn: string
  /** 原始工具 function（保留大小写） */
  rawFunction: string
  /** 工具参数 */
  args: Record<string, unknown>
  /** 翻译函数 */
  tr: Translator
  /** 文件路径参数 */
  filepath: string
  /** 目录路径参数 */
  dirPath: string
  /** 查询词参数 */
  query: string
  /** 命令参数 */
  command: string
  /** 页面地址参数 */
  url: string
  /** 按键参数 */
  key: string
}

/** 按上下文生成文案的函数 */
type LabelHandler = (ctx: LabelContext) => string

/** 文件类工具路径文案配置 */
type PathLabelSpec = {
  /** 提供路径时使用的文案键 */
  key: MessageKey
  /** 缺少路径时使用的文案键 */
  genericKey: MessageKey
  /** 路径来源字段 */
  pathSource: 'filepath' | 'dirPath'
}

const FILE_TOOL_LABELS: ReadonlyMap<string, PathLabelSpec> = new Map([
  ['read_file', { key: 'chat.tool.readingFile', genericKey: 'chat.tool.readingFileGeneric', pathSource: 'filepath' }],
  ['write_file', { key: 'chat.tool.writingFile', genericKey: 'chat.tool.writingFileGeneric', pathSource: 'filepath' }],
  ['replace_in_file', { key: 'chat.tool.replacingFile', genericKey: 'chat.tool.replacingFileGeneric', pathSource: 'filepath' }],
  ['search_in_file', { key: 'chat.tool.searchingInFile', genericKey: 'chat.tool.searchingInFileGeneric', pathSource: 'filepath' }],
  ['find_files', { key: 'chat.tool.findingFiles', genericKey: 'chat.tool.findingFilesGeneric', pathSource: 'dirPath' }],
  ['list_files', { key: 'chat.tool.listingDir', genericKey: 'chat.tool.listingDirGeneric', pathSource: 'dirPath' }],
])

const BROWSER_TOOL_LABELS: ReadonlyMap<string, LabelHandler> = new Map([
  ['browser_view', (ctx) => ctx.tr('chat.tool.viewingPage')],
  [
    'browser_navigate',
    (ctx) =>
      ctx.url
        ? ctx.tr('chat.tool.openingPage', { url: truncate(ctx.url, 80) })
        : ctx.tr('chat.tool.openingPageGeneric'),
  ],
  [
    'browser_restart',
    (ctx) =>
      ctx.url
        ? ctx.tr('chat.tool.restartingBrowser', { url: truncate(ctx.url, 80) })
        : ctx.tr('chat.tool.restartingBrowserGeneric'),
  ],
  ['browser_click', (ctx) => ctx.tr('chat.tool.clicking')],
  ['browser_input', (ctx) => ctx.tr('chat.tool.typing')],
  ['browser_move_mouse', (ctx) => ctx.tr('chat.tool.movingMouse')],
  [
    'browser_press_key',
    (ctx) =>
      ctx.key
        ? ctx.tr('chat.tool.pressingKey', { key: ctx.key })
        : ctx.tr('chat.tool.pressingKeyGeneric'),
  ],
  ['browser_select_option', (ctx) => ctx.tr('chat.tool.selectingOption')],
  ['browser_scroll_up', (ctx) => ctx.tr('chat.tool.scrollingUp')],
  ['browser_scroll_down', (ctx) => ctx.tr('chat.tool.scrollingDown')],
  ['browser_console_exec', (ctx) => ctx.tr('chat.tool.consoleExec')],
  ['browser_console_view', (ctx) => ctx.tr('chat.tool.consoleView')],
])

const SHELL_TOOL_LABELS: ReadonlyMap<string, MessageKey> = new Map([
  ['shell_read_output', 'chat.tool.viewingCommandOutput'],
  ['shell_wait', 'chat.tool.waitingForCommand'],
  ['shell_write_input', 'chat.tool.commandInput'],
  ['shell_kill_process', 'chat.tool.killingProcess'],
])

const A2A_TOOL_LABELS: ReadonlyMap<string, LabelHandler> = new Map([
  ['get_remote_agent_cards', (ctx) => ctx.tr('chat.tool.fetchingAgents')],
  [
    'call_remote_agent',
    (ctx) =>
      ctx.query
        ? ctx.tr('chat.tool.callingAgent', { query: truncate(ctx.query, 40) })
        : ctx.tr('chat.tool.callingAgentGeneric'),
  ],
  [
    'delegate_remote_agents',
    (ctx) => {
      // 批量委派: tasks 数组长度决定并行规模
      const tasks = Array.isArray(ctx.args.tasks) ? ctx.args.tasks : []
      return tasks.length > 0
        ? ctx.tr('chat.tool.delegatingAgents', { count: tasks.length })
        : ctx.tr('chat.tool.delegatingAgentsGeneric')
    },
  ],
])

const KNOWLEDGE_TOOL_LABELS: ReadonlyMap<string, LabelHandler> = new Map([
  [
    'search_knowledge_base',
    (ctx) =>
      ctx.query
        ? ctx.tr('chat.tool.searchingKb', { query: truncate(ctx.query, 40) })
        : ctx.tr('chat.tool.searchingKbGeneric'),
  ],
  ['list_knowledge_bases', (ctx) => ctx.tr('chat.tool.listingKb')],
])

function buildLabelContext(
  data: ToolEvent,
  args: Record<string, unknown>,
  tr: Translator,
): LabelContext {
  return {
    name: (data.name ?? '').toLowerCase(),
    fn: (data.function ?? '').toLowerCase(),
    rawFunction: data.function ?? '',
    args,
    tr,
    filepath: getArg(args, 'filepath', 'path', 'pathname'),
    dirPath: getArg(args, 'dir_path', 'directory', 'dir'),
    query: getArg(args, 'query', 'q'),
    command: getArg(args, 'command', 'cmd', 'script'),
    url: getArg(args, 'url', 'href', 'link'),
    key: getArg(args, 'key'),
  }
}

function labelForFileTool(ctx: LabelContext): string {
  const spec = FILE_TOOL_LABELS.get(ctx.fn)
  if (spec) {
    const path = spec.pathSource === 'filepath' ? ctx.filepath : ctx.dirPath
    return path
      ? ctx.tr(spec.key, { path: truncate(path, 60) })
      : ctx.tr(spec.genericKey)
  }
  if (ctx.filepath) return ctx.tr('chat.tool.visitingFile', { path: truncate(ctx.filepath, 60) })
  if (ctx.dirPath) return ctx.tr('chat.tool.visitingDir', { path: truncate(ctx.dirPath, 60) })
  return ctx.tr('chat.tool.visitingFileGeneric')
}

function labelForBrowserTool(ctx: LabelContext): string {
  const handler = BROWSER_TOOL_LABELS.get(ctx.fn)
  if (handler) return handler(ctx)
  return ctx.url
    ? ctx.tr('chat.tool.openingPage', { url: truncate(ctx.url, 80) })
    : ctx.tr('chat.tool.usingBrowser')
}

function labelForSearchTool(ctx: LabelContext): string {
  return ctx.query
    ? ctx.tr('chat.tool.searching', { query: truncate(ctx.query, 60) })
    : ctx.tr('chat.tool.searchingGeneric')
}

function labelForDeepResearchTool(ctx: LabelContext): string {
  return ctx.query
    ? ctx.tr('chat.tool.researching', { query: truncate(ctx.query, 60) })
    : ctx.tr('chat.tool.researchingGeneric')
}

function labelForShellTool(ctx: LabelContext): string {
  const key = SHELL_TOOL_LABELS.get(ctx.fn)
  if (key) return ctx.tr(key)
  // shell_execute 与未识别 function 共用命令执行文案
  return ctx.command
    ? ctx.tr('chat.tool.executingCommand', { command: truncate(ctx.command, 60) })
    : ctx.tr('chat.tool.executingCommandGeneric')
}

function labelForBashTool(ctx: LabelContext): string {
  const cmd = ctx.command || (typeof ctx.args.input === 'string' ? ctx.args.input : '')
  return cmd
    ? ctx.tr('chat.tool.executingCommand', { command: truncate(cmd, 60) })
    : ctx.tr('chat.tool.executingCommandGeneric')
}

function labelForA2aTool(ctx: LabelContext): string {
  const handler = A2A_TOOL_LABELS.get(ctx.fn)
  return handler ? handler(ctx) : ctx.tr('chat.tool.callingAgentShort')
}

function labelForKnowledgeTool(ctx: LabelContext): string {
  const handler = KNOWLEDGE_TOOL_LABELS.get(ctx.fn)
  return handler ? handler(ctx) : ctx.tr('chat.tool.visitingKb')
}

function labelForMcpTool(ctx: LabelContext): string {
  // 桥接工具(懒加载模式)优先匹配: mcp_tool_search / mcp_tool_describe / mcp_tool_call
  if (ctx.fn === 'mcp_tool_search') {
    return ctx.query
      ? ctx.tr('chat.tool.searchingMcp', { query: truncate(ctx.query, 40) })
      : ctx.tr('chat.tool.searchingMcpGeneric')
  }
  if (ctx.fn === 'mcp_tool_describe') {
    const descName = getArg(ctx.args, 'name')
    return descName
      ? ctx.tr('chat.tool.mcpToolDetail', { name: truncate(stripMcpPrefix(descName), 40) })
      : ctx.tr('chat.tool.mcpToolDetailGeneric')
  }
  if (ctx.fn === 'mcp_tool_call') {
    const callName = getArg(ctx.args, 'name')
    const displayName = callName ? stripMcpPrefix(callName) : ''
    return displayName
      ? ctx.tr('chat.tool.mcpCall', { name: truncate(displayName, 40) })
      : ctx.tr('chat.tool.mcpCallGeneric')
  }
  // 搜索类 MCP 工具(search_web 等)
  if (ctx.fn.includes('search_web') || ctx.fn.includes('search')) {
    return ctx.query
      ? ctx.tr('chat.tool.searching', { query: truncate(ctx.query, 60) })
      : ctx.tr('chat.tool.searchingGeneric')
  }
  // 直接 MCP 工具调用(非懒加载模式): 使用原始 function 名保留大小写
  const directName = stripMcpPrefix(ctx.rawFunction)
  return directName
    ? ctx.tr('chat.tool.mcpCall', { name: truncate(directName, 40) })
    : ctx.tr('chat.tool.mcpCallGeneric')
}

/** 工具文案域分派配置 */
type LabelDomain = {
  /** 判断工具是否归属该域 */
  match: (ctx: LabelContext) => boolean
  /** 生成该域工具文案 */
  label: LabelHandler
}

/** 工具文案域分派表，顺序与既有分支优先级一致 */
const LABEL_DOMAINS: readonly LabelDomain[] = [
  { match: (ctx) => ctx.name === 'file', label: labelForFileTool },
  {
    match: (ctx) => ctx.name === 'browser' || ctx.fn.startsWith('browser_'),
    label: labelForBrowserTool,
  },
  {
    match: (ctx) => ctx.name === 'search' || ctx.fn.includes('search_web'),
    label: labelForSearchTool,
  },
  {
    match: (ctx) => ctx.name === 'deep_research' || ctx.fn === 'deep_research',
    label: labelForDeepResearchTool,
  },
  { match: (ctx) => ctx.name === 'shell', label: labelForShellTool },
  {
    match: (ctx) =>
      ctx.name.includes('bash')
      || ctx.fn === 'run'
      || ctx.fn === 'execute'
      || ctx.fn === 'run_command',
    label: labelForBashTool,
  },
  { match: (ctx) => ctx.name === 'a2a', label: labelForA2aTool },
  { match: (ctx) => ctx.name === 'knowledge', label: labelForKnowledgeTool },
  {
    match: (ctx) => ctx.name === 'mcp' || ctx.name.startsWith('mcp_'),
    label: labelForMcpTool,
  },
]

/**
 * 根据工具 name/function 和 args 生成事件列表中的人性化提示
 */
export function getFriendlyToolLabel(data: ToolEvent | null | undefined): string {
  if (!data) return '—'
  const locale = resolveClientLocale()
  const tr: Translator = (key, params) => translate(locale, key, params)
  const args = data.args && typeof data.args === 'object' ? data.args : {}

  if (isMessageFunction(data.function)) {
    const text = typeof args.text === 'string' ? args.text : ''
    return text || '—'
  }

  const ctx = buildLabelContext(data, args, tr)
  for (const domain of LABEL_DOMAINS) {
    if (domain.match(ctx)) return domain.label(ctx)
  }
  return tr('chat.tool.generic')
}
