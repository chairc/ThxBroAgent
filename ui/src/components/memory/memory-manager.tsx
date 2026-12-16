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

import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Textarea } from '@/components/ui/textarea'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { memoryApi, type UserMemoryItem } from '@/lib/api/memory'
import { projectApi } from '@/lib/api/project'
import type { Project } from '@/lib/api/types'
import { useMotion } from '@/providers/motion-provider'

/** 记忆类别到文案键的映射(顺序即展示顺序) */
const CATEGORY_MESSAGE_KEYS = {
  preference: {
    label: 'memory.category.preference',
    description: 'memory.category.preferenceDesc',
  },
  fact: { label: 'memory.category.fact', description: 'memory.category.factDesc' },
  project: { label: 'memory.category.project', description: 'memory.category.projectDesc' },
} as const satisfies Record<
  UserMemoryItem['category'],
  { label: MessageKey; description: MessageKey }
>

/**
 * 我的记忆管理(M1/L2): 跨会话沉淀的用户偏好与事实
 *
 * 列表卡片式单栏布局: 顶部新增表单(内容+类别), 列表按更新时间倒序,
 * 删除经确认弹窗(软删)。Agent 会话启动时自动冻结快照注入, 无需人工干预。
 */
export function MemoryManager() {
  const features = useUiFeatures()
  const { enabled: motionEnabled } = useMotion()
  const { t, locale } = useI18n()
  const [memories, setMemories] = useState<UserMemoryItem[]>([])
  const [loading, setLoading] = useState(true)
  // 新增表单
  const [content, setContent] = useState('')
  const [category, setCategory] = useState<UserMemoryItem['category']>('fact')
  const [saving, setSaving] = useState(false)
  // 删除确认
  const [pendingDelete, setPendingDelete] = useState<UserMemoryItem | null>(null)
  const [deleting, setDeleting] = useState(false)
  // P1-1 项目级记忆: 项目名解析与筛选(仅开关开启时加载)
  const [projects, setProjects] = useState<Project[]>([])
  const [projectFilter, setProjectFilter] = useState<string>('all')

  const loadMemories = useCallback(async () => {
    try {
      const data = await memoryApi.listMemories()
      setMemories(data.memories || [])
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('memory.toast.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    deferTask(loadMemories)
  }, [loadMemories])

  // 项目名解析: 开关关闭时不请求、不渲染任何项目相关 UI(等价现状)
  useEffect(() => {
    if (!features.project_memory) return
    let alive = true
    projectApi
      .listProjects()
      .then((data) => {
        if (alive) setProjects(data.projects || [])
      })
      .catch(() => {
        // 项目名解析失败时回落展示 id 前缀, 不打扰用户
      })
    return () => {
      alive = false
    }
  }, [features.project_memory])

  const projectNames = useMemo(() => {
    const map = new Map<string, string>()
    for (const project of projects) map.set(project.project_id, project.name)
    return map
  }, [projects])

  // 仅展示当前记忆实际涉及的项目, 避免筛选条被空项目占满
  const projectOptions = useMemo(() => {
    const ids = new Set<string>()
    for (const memory of memories) {
      if (memory.project_id) ids.add(memory.project_id)
    }
    return Array.from(ids)
  }, [memories])

  const visibleMemories = useMemo(() => {
    if (!features.project_memory || projectFilter === 'all') return memories
    if (projectFilter === 'shared') return memories.filter((m) => !m.project_id)
    return memories.filter((m) => m.project_id === projectFilter)
  }, [features.project_memory, projectFilter, memories])

  const projectLabel = (projectId: string) =>
    projectNames.get(projectId) ?? projectId.slice(0, 8)

  const handleCreate = async () => {
    const trimmed = content.trim()
    if (!trimmed) {
      toast.error(t('memory.toast.contentRequired'))
      return
    }
    setSaving(true)
    try {
      await memoryApi.createMemory({ content: trimmed, category })
      toast.success(t('memory.toast.created'))
      setContent('')
      await loadMemories()
    } catch (e) {
      // 后端对同文重复返回409, message透传展示
      toast.error(e instanceof Error ? e.message : t('memory.toast.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await memoryApi.deleteMemory(pendingDelete.memory_id)
      toast.success(t('memory.toast.deleted'))
      setPendingDelete(null)
      await loadMemories()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('memory.toast.deleteFailed'))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      {/* 新增表单 */}
      <div className="rounded-lg border bg-card p-4 flex flex-col gap-3">
        <Textarea
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder={t('memory.contentPlaceholder')}
          rows={2}
          maxLength={500}
        />
        <div className="flex items-center gap-2 flex-wrap">
          {(Object.keys(CATEGORY_MESSAGE_KEYS) as UserMemoryItem['category'][]).map((key) => (
            <button
              key={key}
              type="button"
              title={t(CATEGORY_MESSAGE_KEYS[key].description)}
              onClick={() => setCategory(key)}
              className={`rounded-full border px-3 py-1 text-xs transition-colors cursor-pointer ${
                category === key
                  ? 'border-primary bg-primary text-primary-foreground'
                  : 'bg-background text-muted-foreground hover:bg-muted'
              }`}
            >
              {t(CATEGORY_MESSAGE_KEYS[key].label)}
            </button>
          ))}
          <Button
            size="sm"
            className="ml-auto"
            disabled={saving || !content.trim()}
            onClick={handleCreate}
          >
            {saving ? t('memory.saving') : t('memory.submit')}
          </Button>
        </div>
      </div>

      {/* 项目筛选(P1-1: 仅开关开启且存在项目域记忆时展示) */}
      {features.project_memory && memories.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted-foreground">{t('memory.projectFilter.label')}</span>
          {[
            { key: 'all', label: t('memory.projectFilter.all') },
            ...(memories.some((m) => !m.project_id)
              ? [{ key: 'shared', label: t('memory.projectFilter.shared') }]
              : []),
            ...projectOptions.map((id) => ({ key: id, label: projectLabel(id) })),
          ].map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => setProjectFilter(option.key)}
              className={`rounded-full border px-3 py-1 text-xs transition-colors cursor-pointer ${
                projectFilter === option.key
                  ? 'border-primary bg-primary text-primary-foreground'
                  : 'bg-background text-muted-foreground hover:bg-muted'
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      )}

      {/* 记忆列表 */}
      <div>
        {loading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">{t('memory.loading')}</p>
        ) : memories.length === 0 ? (
          <div className={`py-12 text-center text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            {t('memory.empty')}
          </div>
        ) : visibleMemories.length === 0 ? (
          <div className={`py-12 text-center text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            {t('memory.emptyFiltered')}
          </div>
        ) : (
          <ul className="flex flex-col gap-2">
            {visibleMemories.map((m, index) => (
              <li
                key={m.memory_id}
                className={`rounded-lg border bg-card px-4 py-3 flex items-start gap-3${motionEnabled ? ' motion-list-item' : ''}`}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <span className="mt-0.5 shrink-0 rounded-full bg-muted px-2.5 py-0.5 text-xs text-muted-foreground">
                  {t(CATEGORY_MESSAGE_KEYS[m.category].label)}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm leading-relaxed break-words">{m.content}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {features.project_memory && m.project_id && (
                      <span className="mr-1 rounded bg-muted px-1.5 py-0.5">
                        {t('memory.projectTag', { name: projectLabel(m.project_id) })}
                      </span>
                    )}
                    {m.source_session_id ? t('memory.source.session') : t('memory.source.manual')} ·{' '}
                    {m.updated_at ? new Date(m.updated_at).toLocaleString(locale) : ''}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  className="shrink-0 text-destructive hover:text-destructive"
                  onClick={() => setPendingDelete(m)}
                >
                  {t('common.delete')}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        description={
          <>
            {t('memory.delete.description')}
            <br />
            <span className="text-xs">{pendingDelete?.content}</span>
          </>
        }
        loading={deleting}
        onConfirm={handleDelete}
      />
    </div>
  )
}
