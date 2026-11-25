'use client'

import { Wrench } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type McpToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

export function McpTool({ label, status, onClick }: McpToolProps) {
  return <ToolBadge icon={Wrench} label={label} status={status} onClick={onClick} />
}
