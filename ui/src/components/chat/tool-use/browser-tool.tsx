'use client'

import { Globe } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type BrowserToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

export function BrowserTool({ label, status, onClick }: BrowserToolProps) {
  return <ToolBadge icon={Globe} label={label} status={status} onClick={onClick} />
}
