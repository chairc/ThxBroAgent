'use client'

import { Microscope } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type DeepResearchToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

/**
 * 深度研究工具列表项 - 与 SearchTool 风格一致的徽标组件
 */
export function DeepResearchTool({ label, status, onClick }: DeepResearchToolProps) {
  return <ToolBadge icon={Microscope} label={label} status={status} onClick={onClick} />
}
