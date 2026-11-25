'use client'

import { FileSearch } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type FileToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

export function FileTool({ label, status, onClick }: FileToolProps) {
  return <ToolBadge icon={FileSearch} label={label} status={status} onClick={onClick} />
}
