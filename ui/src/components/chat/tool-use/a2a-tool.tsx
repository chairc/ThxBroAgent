'use client'

import { Bot } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type A2aToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

export function A2aTool({ label, status, onClick }: A2aToolProps) {
  return <ToolBadge icon={Bot} label={label} status={status} onClick={onClick} />
}
