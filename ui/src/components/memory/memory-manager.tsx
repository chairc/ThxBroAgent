'use client'

import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/defer'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { PageHeader } from '@/components/ui/page-header'
import { Textarea } from '@/components/ui/textarea'
import { useUiFeatures } from '@/hooks/use-ui-features'
import {
  memoryApi,
  MEMORY_CATEGORY_META,
  type UserMemoryItem,
} from '@/lib/api/memory'
import { projectApi } from '@/lib/api/project'
import type { Project } from '@/lib/api/types'
import { useMotion } from '@/providers/motion-provider'

/**
 * 我的记忆管理(M1/L2): 跨会话沉淀的用户偏好与事实
 *
 * 列表卡片式单栏布局: 顶部新增表单(内容+类别), 列表按更新时间倒序,
 * 删除经确认弹窗(软删)。Agent 会话启动时自动冻结快照注入, 无需人工干预。
 */
export function MemoryManager() {
  const features = useUiFeatures()
  const { enabled: motionEnabled } = useMotion()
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
      toast.error(e instanceof Error ? e.message : '加载记忆失败')
    } finally {
      setLoading(false)
    }
  }, [])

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
      toast.error('记忆内容不能为空')
      return
    }
    setSaving(true)
    try {
      await memoryApi.createMemory({ content: trimmed, category })
      toast.success('记忆已保存')
      setContent('')
      await loadMemories()
    } catch (e) {
      // 后端对同文重复返回409, message透传展示
      toast.error(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await memoryApi.deleteMemory(pendingDelete.memory_id)
      toast.success('记忆已删除')
      setPendingDelete(null)
      await loadMemories()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '删除失败')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <PageHeader
        title="我的记忆"
        description="跨会话记住您的偏好与事实：会话启动时自动注入，也可由智能体在对话中随时沉淀与检索。"
      />

      {/* 新增表单 */}
      <section className="shrink-0 px-6 pt-4 pb-4">
        <div className="rounded-lg border bg-card p-4 flex flex-col gap-3">
          <Textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="一句话陈述，如：偏好中文简洁回复；报表交付优先用 Markdown"
            rows={2}
            maxLength={500}
          />
          <div className="flex items-center gap-2 flex-wrap">
            {(Object.keys(MEMORY_CATEGORY_META) as UserMemoryItem['category'][]).map((key) => (
              <button
                key={key}
                type="button"
                title={MEMORY_CATEGORY_META[key].description}
                onClick={() => setCategory(key)}
                className={`rounded-full border px-3 py-1 text-xs transition-colors cursor-pointer ${
                  category === key
                    ? 'border-primary bg-primary text-primary-foreground'
                    : 'bg-background text-muted-foreground hover:bg-muted'
                }`}
              >
                {MEMORY_CATEGORY_META[key].label}
              </button>
            ))}
            <Button
              size="sm"
              className="ml-auto"
              disabled={saving || !content.trim()}
              onClick={handleCreate}
            >
              {saving ? '保存中…' : '保存记忆'}
            </Button>
          </div>
        </div>
      </section>

      {/* 项目筛选(P1-1: 仅开关开启且存在项目域记忆时展示) */}
      {features.project_memory && memories.length > 0 && (
        <section className="shrink-0 px-6 pb-3 flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted-foreground">按项目筛选</span>
          {[
            { key: 'all', label: '全部' },
            ...(memories.some((m) => !m.project_id)
              ? [{ key: 'shared', label: '共享' }]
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
        </section>
      )}

      {/* 记忆列表 */}
      <section className="flex-1 min-h-0 overflow-y-auto px-6 pb-6">
        {loading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">加载中…</p>
        ) : memories.length === 0 ? (
          <div className={`py-12 text-center text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            暂无记忆。可在对话中让智能体记住您的偏好，或使用上方表单手动添加。
          </div>
        ) : visibleMemories.length === 0 ? (
          <div className={`py-12 text-center text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            当前筛选下暂无记忆。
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
                  {MEMORY_CATEGORY_META[m.category]?.label ?? m.category}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm leading-relaxed break-words">{m.content}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {features.project_memory && m.project_id && (
                      <span className="mr-1 rounded bg-muted px-1.5 py-0.5">
                        项目：{projectLabel(m.project_id)}
                      </span>
                    )}
                    {m.source_session_id ? '对话沉淀' : '手动添加'} ·{' '}
                    {m.updated_at ? new Date(m.updated_at).toLocaleString('zh-CN') : ''}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  className="shrink-0 text-destructive hover:text-destructive"
                  onClick={() => setPendingDelete(m)}
                >
                  删除
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        description={
          <>
            确定删除该记忆吗？删除后新会话将不再注入此内容。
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
