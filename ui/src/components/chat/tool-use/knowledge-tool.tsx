'use client'

import { BookOpen } from 'lucide-react'
import { ToolBadge } from './tool-badge'
import type { ToolRunStatus } from './utils'

export type KnowledgeToolProps = Readonly<{
  label: string
  status?: ToolRunStatus | null
  onClick?: () => void
}>

export function KnowledgeTool({ label, status, onClick }: KnowledgeToolProps) {
  return <ToolBadge icon={BookOpen} label={label} status={status} onClick={onClick} />
}
