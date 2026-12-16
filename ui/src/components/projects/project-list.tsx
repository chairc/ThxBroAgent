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

'use client'

import { useState } from 'react'
import { ChevronRight, Folder, MoreHorizontal, Pencil, Plus, Trash } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ProjectFormDialog } from '@/components/projects/project-form-dialog'
import { usePanelMenu } from '@/hooks/use-panel-menu'
import { useProjects } from '@/providers/projects-provider'
import { useSessions } from '@/hooks/use-sessions'
import { useI18n } from '@/i18n/provider'
import type { Project } from '@/lib/api'

/** 单个项目条目: 点击选中/取消, 悬停省略号按钮即展开操作菜单 */
function ProjectItem({
  project,
  isActive,
  count,
  onToggle,
  onRename,
  onDelete,
}: {
  project: Project
  isActive: boolean
  count: number
  onToggle: () => void
  onRename: () => void
  onDelete: () => void
}) {
  // 省略号菜单(点击展开): 菜单打开期间锁定左侧悬停浮层, 避免面板收起
  const { open, setMenuOpen } = usePanelMenu()
  const { t } = useI18n()

  return (
    <div
      className={`group/project flex items-center gap-2 rounded-md px-2 py-1.5 cursor-pointer text-sm ${
        isActive ? 'bg-sidebar-accent' : 'hover:bg-sidebar-accent'
      }`}
      onClick={onToggle}
    >
      <Folder className="h-4 w-4 shrink-0 text-muted-foreground" />
      <span className="flex-1 truncate">{project.name}</span>
      <span className="text-xs text-muted-foreground shrink-0">{count}</span>
      <DropdownMenu open={open} onOpenChange={setMenuOpen} modal={false}>
        <DropdownMenuTrigger asChild>
          <Button
            size="icon-xs"
            variant="ghost"
            className="cursor-pointer focus-visible:ring-0 opacity-0 group-hover/project:opacity-100 data-[state=open]:opacity-100"
            onClick={(e) => e.stopPropagation()}
          >
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          align="start"
          side="right"
        >
          <DropdownMenuItem
            className="cursor-pointer"
            onClick={(e) => {
              e.stopPropagation()
              onRename()
            }}
          >
            <Pencil />
            {t('common.rename')}
          </DropdownMenuItem>
          <DropdownMenuItem
            variant="destructive"
            className="cursor-pointer"
            onClick={(e) => {
              e.stopPropagation()
              onDelete()
            }}
          >
            <Trash />
            {t('common.delete')}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  )
}

/**
 * 项目区(左侧面板第二部分)
 *
 * 交互:
 *  - 点击项目 → 选中/取消选中(任务区据此过滤展示该项目下的对话)
 *  - 右上角「+」→ 新建项目
 *  - 条目「⋯」→ 重命名 / 删除(删除仅解绑归属, 不删除对话)
 */
export function ProjectList() {
  const {
    projects,
    loading,
    activeProjectId,
    setActiveProjectId,
    createProject,
    renameProject,
    deleteProject,
  } = useProjects()
  const { sessions } = useSessions()
  const { t } = useI18n()

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<{ id: string; name: string } | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null)
  const [deleting, setDeleting] = useState(false)
  // 项目区收起状态(点击「项目」标题切换)
  const [collapsed, setCollapsed] = useState(false)

  // 各项目下的对话数(用于条目右侧计数展示)
  const countByProject = new Map<string, number>()
  for (const s of sessions) {
    if (s.project_id) {
      countByProject.set(s.project_id, (countByProject.get(s.project_id) || 0) + 1)
    }
  }

  const handleDeleteConfirm = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    const success = await deleteProject(deleteTarget.id)
    setDeleting(false)
    if (success) {
      setDeleteTarget(null)
    }
  }

  return (
    <div className="flex flex-col min-h-0">
      {/* 区块标题(点击可收起/展开) + 新建项目 */}
      <div className="flex items-center justify-between px-2 mb-1">
        <button
          type="button"
          title={collapsed ? t('projects.expand') : t('projects.collapse')}
          onClick={() => setCollapsed((v) => !v)}
          className="flex items-center gap-1 min-w-0 text-sm font-medium text-muted-foreground hover:text-foreground cursor-pointer"
        >
          <ChevronRight
            className={`h-3 w-3 shrink-0 transition-transform ${collapsed ? '' : 'rotate-90'}`}
          />
          <span className="truncate">{t('projects.title')}</span>
        </button>
        <Button
          size="icon-xs"
          variant="ghost"
          className="cursor-pointer"
          title={t('projects.new')}
          onClick={() => {
            setEditing(null)
            setFormOpen(true)
          }}
        >
          <Plus />
        </Button>
      </div>

      {/* 项目列表(收起时隐藏) */}
      {!collapsed && (
        <div className="flex flex-col gap-0.5 overflow-y-auto max-h-52">
          {loading && projects.length === 0 && (
            <span className="px-2 py-1.5 text-sm text-muted-foreground">{t('common.loading')}</span>
          )}

          {!loading && projects.length === 0 && (
            <span className="px-2 py-1.5 text-sm text-muted-foreground">{t('projects.empty')}</span>
          )}

          {projects.map((project) => (
            <ProjectItem
              key={project.project_id}
              project={project}
              isActive={activeProjectId === project.project_id}
              count={countByProject.get(project.project_id) || 0}
              onToggle={() =>
                setActiveProjectId(
                  activeProjectId === project.project_id ? null : project.project_id
                )
              }
              onRename={() => {
                setEditing({ id: project.project_id, name: project.name })
                setFormOpen(true)
              }}
              onDelete={() => setDeleteTarget({ id: project.project_id, name: project.name })}
            />
          ))}
        </div>
      )}

      {/* 新建/重命名弹窗(复用同一表单) */}
      <ProjectFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        title={editing ? t('projects.renameTitle') : t('projects.createTitle')}
        confirmText={editing ? t('common.save') : t('common.create')}
        initialName={editing?.name || ''}
        onSubmit={(name) =>
          editing ? renameProject(editing.id, name) : createProject(name).then(Boolean)
        }
      />

      {/* 删除确认 */}
      <ConfirmDialog
        open={!!deleteTarget}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title={t('projects.confirmDeleteTitle')}
        description={t('projects.confirmDeleteDescription', { name: deleteTarget?.name ?? '' })}
        confirmText={t('common.confirmDelete')}
        cancelText={t('common.cancel')}
        loading={deleting}
        onConfirm={() => void handleDeleteConfirm()}
      />
    </div>
  )
}
