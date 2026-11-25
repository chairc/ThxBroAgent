'use client'

import { Terminal } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type BashToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

export function BashTool({ label, status, onClick }: BashToolProps) {
  return <ToolBadge icon={Terminal} label={label} status={status} onClick={onClick} />
}
