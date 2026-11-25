'use client'

import type { ComponentType } from 'react'
import type { ToolEvent } from '@/lib/api/types'
import { getToolKind, getFriendlyToolLabel, getToolRunStatus } from './utils'
import type { ToolKind, ToolRunStatus } from './utils'
import { MessageTool } from './message-tool'
import { FileTool } from './file-tool'
import { BashTool } from './bash-tool'
import { SearchTool } from './search-tool'
import { DeepResearchTool } from './deep-research-tool'
import { BrowserTool } from './browser-tool'
import { McpTool } from './mcp-tool'
import { A2aTool } from './a2a-tool'
import { KnowledgeTool } from './knowledge-tool'
import { DefaultTool } from './default-tool'

export type { ToolKind, ToolRunStatus } from './utils'
export { getToolKind, getFriendlyToolLabel, getToolRunStatus } from './utils'
export { MessageTool } from './message-tool'
export { FileTool } from './file-tool'
export { BashTool } from './bash-tool'
export { SearchTool } from './search-tool'
export { DeepResearchTool } from './deep-research-tool'
export { BrowserTool } from './browser-tool'
export { McpTool } from './mcp-tool'
export { A2aTool } from './a2a-tool'
export { KnowledgeTool } from './knowledge-tool'
export { DefaultTool } from './default-tool'
export { ToolBadge } from './tool-badge'

export type ToolUseProps = Readonly<{
  data?: ToolEvent | null
  onClick?: () => void
}>

const TOOL_COMPONENTS: Record<ToolKind, ComponentType<{ label: string; status?: ToolRunStatus | null; onClick?: () => void }>> = {
  message: MessageTool,
  bash: BashTool,
  file: FileTool,
  search: SearchTool,
  deep_research: DeepResearchTool,
  browser: BrowserTool,
  mcp: McpTool,
  a2a: A2aTool,
  knowledge: KnowledgeTool,
  default: DefaultTool,
}

export function ToolUse({ data, onClick }: ToolUseProps) {
  const label = getFriendlyToolLabel(data)
  const kind = getToolKind(data)
  const status = getToolRunStatus(data)
  const Component = TOOL_COMPONENTS[kind]
  return <Component label={label} status={status} onClick={onClick} />
}

