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

import { beforeEach, describe, expect, it } from 'vitest'
import type { ToolEvent } from '@/lib/api/types'
import { translate } from '@/i18n/translate'
import type { MessageKey, MessageParams } from '@/i18n/types'
import { getFriendlyToolLabel, getToolKind } from './utils'

const tr = (key: MessageKey, params?: MessageParams) => translate('en-US', key, params)

function tool(name: string, fn: string, args: Record<string, unknown> = {}): ToolEvent {
  return { name, function: fn, args }
}

beforeEach(() => {
  document.cookie = 'NEXT_LOCALE=; max-age=0; path=/'
  document.documentElement.lang = 'en-US'
})

describe('getToolKind', () => {
  it('空事件降级为 default', () => {
    expect(getToolKind(null)).toBe('default')
    expect(getToolKind(undefined)).toBe('default')
  })

  it('消息类工具按原始 function 大小写敏感匹配', () => {
    expect(getToolKind(tool('', 'message_notify_user'))).toBe('message')
    expect(getToolKind(tool('', 'message_ask_user'))).toBe('message')
    expect(getToolKind(tool('', 'MESSAGE_ASK_USER'))).toBe('default')
  })

  it('按规则表顺序识别 bash / file / mcp / deep_research / search / browser / a2a / knowledge', () => {
    expect(getToolKind(tool('shell', 'unknown'))).toBe('bash')
    expect(getToolKind(tool('custom', 'run'))).toBe('bash')
    expect(getToolKind(tool('my_bash', ''))).toBe('bash')
    expect(getToolKind(tool('file_mcp', ''))).toBe('file')
    expect(getToolKind(tool('mcp_weather', ''))).toBe('mcp')
    expect(getToolKind(tool('mcp', ''))).toBe('mcp')
    expect(getToolKind(tool('deep_research', 'search_web'))).toBe('deep_research')
    expect(getToolKind(tool('anything', 'search_web'))).toBe('search')
    expect(getToolKind(tool('search', ''))).toBe('search')
    expect(getToolKind(tool('my_browser', ''))).toBe('browser')
    expect(getToolKind(tool('custom', 'browser_click'))).toBe('browser')
    expect(getToolKind(tool('remote_a2a_agent', ''))).toBe('a2a')
    expect(getToolKind(tool('my_knowledge', ''))).toBe('knowledge')
    expect(getToolKind(tool('unknown', 'unknown'))).toBe('default')
  })

  it('mcp 工具中的 search_web 子串不误判为 search', () => {
    expect(getToolKind(tool('mcp_server', 'mcp_search_web'))).toBe('mcp')
  })
})

describe('getFriendlyToolLabel', () => {
  it('空事件与消息工具文案', () => {
    expect(getFriendlyToolLabel(null)).toBe('—')
    expect(getFriendlyToolLabel(tool('', 'message_notify_user', { text: '已完成' }))).toBe('已完成')
    expect(getFriendlyToolLabel(tool('', 'message_ask_user', {}))).toBe('—')
    expect(getFriendlyToolLabel(tool('', 'MESSAGE_ASK_USER', { text: 'x' }))).toBe(tr('chat.tool.generic'))
  })

  it('文件类工具按 function 映射路径文案与降级文案', () => {
    expect(getFriendlyToolLabel(tool('file', 'read_file', { filepath: '/a/b.ts' })))
      .toBe(tr('chat.tool.readingFile', { path: '/a/b.ts' }))
    expect(getFriendlyToolLabel(tool('file', 'write_file', { path: 'a'.repeat(65) })))
      .toBe(tr('chat.tool.writingFile', { path: `${'a'.repeat(60)}…` }))
    expect(getFriendlyToolLabel(tool('file', 'replace_in_file', {})))
      .toBe(tr('chat.tool.replacingFileGeneric'))
    expect(getFriendlyToolLabel(tool('file', 'search_in_file', { pathname: 'c.ts' })))
      .toBe(tr('chat.tool.searchingInFile', { path: 'c.ts' }))
    expect(getFriendlyToolLabel(tool('file', 'find_files', { dir_path: '/src' })))
      .toBe(tr('chat.tool.findingFiles', { path: '/src' }))
    expect(getFriendlyToolLabel(tool('file', 'list_files', { directory: '/lib' })))
      .toBe(tr('chat.tool.listingDir', { path: '/lib' }))
    expect(getFriendlyToolLabel(tool('file', 'list_files', {})))
      .toBe(tr('chat.tool.listingDirGeneric'))
    expect(getFriendlyToolLabel(tool('file', 'stat_file', { path: 'x.ts' })))
      .toBe(tr('chat.tool.visitingFile', { path: 'x.ts' }))
    expect(getFriendlyToolLabel(tool('file', 'stat_file', { dir: '/tmp' })))
      .toBe(tr('chat.tool.visitingDir', { path: '/tmp' }))
    expect(getFriendlyToolLabel(tool('file', 'stat_file', {})))
      .toBe(tr('chat.tool.visitingFileGeneric'))
  })

  it('浏览器工具映射表与未知 function 降级', () => {
    expect(getFriendlyToolLabel(tool('browser', 'browser_view')))
      .toBe(tr('chat.tool.viewingPage'))
    expect(getFriendlyToolLabel(tool('other', 'browser_click')))
      .toBe(tr('chat.tool.clicking'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_navigate', { url: 'https://a.test' })))
      .toBe(tr('chat.tool.openingPage', { url: 'https://a.test' }))
    expect(getFriendlyToolLabel(tool('browser', 'browser_navigate', {})))
      .toBe(tr('chat.tool.openingPageGeneric'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_restart', { link: 'https://b.test' })))
      .toBe(tr('chat.tool.restartingBrowser', { url: 'https://b.test' }))
    expect(getFriendlyToolLabel(tool('browser', 'browser_restart', {})))
      .toBe(tr('chat.tool.restartingBrowserGeneric'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_input')))
      .toBe(tr('chat.tool.typing'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_move_mouse')))
      .toBe(tr('chat.tool.movingMouse'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_press_key', { key: 'Enter' })))
      .toBe(tr('chat.tool.pressingKey', { key: 'Enter' }))
    expect(getFriendlyToolLabel(tool('browser', 'browser_press_key', {})))
      .toBe(tr('chat.tool.pressingKeyGeneric'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_select_option')))
      .toBe(tr('chat.tool.selectingOption'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_scroll_up')))
      .toBe(tr('chat.tool.scrollingUp'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_scroll_down')))
      .toBe(tr('chat.tool.scrollingDown'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_console_exec')))
      .toBe(tr('chat.tool.consoleExec'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_console_view')))
      .toBe(tr('chat.tool.consoleView'))
    expect(getFriendlyToolLabel(tool('browser', 'browser_unknown', { href: 'https://c.test' })))
      .toBe(tr('chat.tool.openingPage', { url: 'https://c.test' }))
    expect(getFriendlyToolLabel(tool('browser', 'browser_unknown', {})))
      .toBe(tr('chat.tool.usingBrowser'))
  })

  it('搜索与深度研究文案', () => {
    expect(getFriendlyToolLabel(tool('search', 'anything', { q: 'x'.repeat(65) })))
      .toBe(tr('chat.tool.searching', { query: `${'x'.repeat(60)}…` }))
    expect(getFriendlyToolLabel(tool('other', 'search_web', {})))
      .toBe(tr('chat.tool.searchingGeneric'))
    expect(getFriendlyToolLabel(tool('custom', 'prefix_search_web', { query: 'q' })))
      .toBe(tr('chat.tool.searching', { query: 'q' }))
    expect(getFriendlyToolLabel(tool('deep_research', 'x', { query: 'topic' })))
      .toBe(tr('chat.tool.researching', { query: 'topic' }))
    expect(getFriendlyToolLabel(tool('other', 'deep_research', {})))
      .toBe(tr('chat.tool.researchingGeneric'))
  })

  it('shell 与 bash 类工具文案', () => {
    expect(getFriendlyToolLabel(tool('shell', 'shell_execute', { cmd: 'ls' })))
      .toBe(tr('chat.tool.executingCommand', { command: 'ls' }))
    expect(getFriendlyToolLabel(tool('shell', 'unknown', {})))
      .toBe(tr('chat.tool.executingCommandGeneric'))
    expect(getFriendlyToolLabel(tool('shell', 'shell_read_output')))
      .toBe(tr('chat.tool.viewingCommandOutput'))
    expect(getFriendlyToolLabel(tool('shell', 'shell_wait')))
      .toBe(tr('chat.tool.waitingForCommand'))
    expect(getFriendlyToolLabel(tool('shell', 'shell_write_input')))
      .toBe(tr('chat.tool.commandInput'))
    expect(getFriendlyToolLabel(tool('shell', 'shell_kill_process')))
      .toBe(tr('chat.tool.killingProcess'))
    expect(getFriendlyToolLabel(tool('my_bash', 'run', { script: 'pwd' })))
      .toBe(tr('chat.tool.executingCommand', { command: 'pwd' }))
    expect(getFriendlyToolLabel(tool('custom', 'execute', { input: 'echo hi' })))
      .toBe(tr('chat.tool.executingCommand', { command: 'echo hi' }))
    expect(getFriendlyToolLabel(tool('custom', 'run_command', {})))
      .toBe(tr('chat.tool.executingCommandGeneric'))
  })

  it('a2a 与 knowledge 工具文案', () => {
    expect(getFriendlyToolLabel(tool('a2a', 'get_remote_agent_cards')))
      .toBe(tr('chat.tool.fetchingAgents'))
    expect(getFriendlyToolLabel(tool('a2a', 'call_remote_agent', { query: 'q'.repeat(45) })))
      .toBe(tr('chat.tool.callingAgent', { query: `${'q'.repeat(40)}…` }))
    expect(getFriendlyToolLabel(tool('a2a', 'call_remote_agent', {})))
      .toBe(tr('chat.tool.callingAgentGeneric'))
    expect(getFriendlyToolLabel(tool('a2a', 'delegate_remote_agents', { tasks: [{}, {}] })))
      .toBe(tr('chat.tool.delegatingAgents', { count: 2 }))
    expect(getFriendlyToolLabel(tool('a2a', 'delegate_remote_agents', {})))
      .toBe(tr('chat.tool.delegatingAgentsGeneric'))
    expect(getFriendlyToolLabel(tool('a2a', 'other')))
      .toBe(tr('chat.tool.callingAgentShort'))
    expect(getFriendlyToolLabel(tool('knowledge', 'search_knowledge_base', { query: 'doc' })))
      .toBe(tr('chat.tool.searchingKb', { query: 'doc' }))
    expect(getFriendlyToolLabel(tool('knowledge', 'search_knowledge_base', {})))
      .toBe(tr('chat.tool.searchingKbGeneric'))
    expect(getFriendlyToolLabel(tool('knowledge', 'list_knowledge_bases')))
      .toBe(tr('chat.tool.listingKb'))
    expect(getFriendlyToolLabel(tool('knowledge', 'other')))
      .toBe(tr('chat.tool.visitingKb'))
  })

  it('mcp 桥接工具、搜索工具与直接调用文案', () => {
    expect(getFriendlyToolLabel(tool('mcp', 'mcp_tool_search', { query: 'weather' })))
      .toBe(tr('chat.tool.searchingMcp', { query: 'weather' }))
    expect(getFriendlyToolLabel(tool('mcp', 'mcp_tool_search', {})))
      .toBe(tr('chat.tool.searchingMcpGeneric'))
    expect(getFriendlyToolLabel(tool('mcp', 'mcp_tool_describe', { name: 'mcp_srv_tool' })))
      .toBe(tr('chat.tool.mcpToolDetail', { name: 'srv_tool' }))
    expect(getFriendlyToolLabel(tool('mcp', 'mcp_tool_describe', {})))
      .toBe(tr('chat.tool.mcpToolDetailGeneric'))
    expect(getFriendlyToolLabel(tool('mcp', 'mcp_tool_call', { name: 'mcp_srv_run' })))
      .toBe(tr('chat.tool.mcpCall', { name: 'srv_run' }))
    expect(getFriendlyToolLabel(tool('mcp', 'mcp_tool_call', {})))
      .toBe(tr('chat.tool.mcpCallGeneric'))
    expect(getFriendlyToolLabel(tool('mcp_srv', 'mcp_srv_search_web', { query: 'q' })))
      .toBe(tr('chat.tool.searching', { query: 'q' }))
    expect(getFriendlyToolLabel(tool('mcp_srv', 'mcp_srv_search', {})))
      .toBe(tr('chat.tool.searchingGeneric'))
    expect(getFriendlyToolLabel(tool('mcp_server_getDetail', 'mcp_MyServer_GetDetail')))
      .toBe(tr('chat.tool.mcpCall', { name: 'MyServer_GetDetail' }))
    expect(getFriendlyToolLabel(tool('mcp', '')))
      .toBe(tr('chat.tool.mcpCallGeneric'))
  })

  it('未知工具与分派优先级保持既有行为', () => {
    expect(getFriendlyToolLabel(tool('unknown', 'unknown'))).toBe(tr('chat.tool.generic'))
    expect(getFriendlyToolLabel(tool('file', 'run', { path: 'a.ts' })))
      .toBe(tr('chat.tool.visitingFile', { path: 'a.ts' }))
    expect(getFriendlyToolLabel(tool('deep_research', 'search_web', { query: 'q' })))
      .toBe(tr('chat.tool.searching', { query: 'q' }))
  })
})
