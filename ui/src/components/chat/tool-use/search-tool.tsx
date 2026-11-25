'use client'

import { Search } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type SearchToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

export function SearchTool({ label, status, onClick }: SearchToolProps) {
  return <ToolBadge icon={Search} label={label} status={status} onClick={onClick} />
}
