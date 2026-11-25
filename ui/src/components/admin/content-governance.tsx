'use client'

import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Archive, Ban, RefreshCw } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { adminApi } from '@/lib/api'
import { withMinDuration } from '@/lib/utils'
import { MEMORY_CATEGORY_META } from '@/lib/api/memory'
import type { AdminMemoryItem, AdminPersonalSkillItem } from '@/lib/api/types'

/** 记忆状态展示(与后端 user_memories.status 对齐) */
export const MEMORY_STATUS_META: Record<AdminMemoryItem['status'], { label: string; tone: string }> = {
  active: { label: '生效中', tone: 'bg-emerald-500/10 text-emerald-600' },
  archived: { label: '已归档', tone: 'bg-muted text-muted-foreground' },
}

/** 技能状态展示(与后端 personal skill status 对齐) */
export const PERSONAL_SKILL_STATUS_META: Record<AdminPersonalSkillItem['status'], { label: string; tone: string }> = {
  enabled: { label: '生效中', tone: 'bg-emerald-500/10 text-emerald-600' },
  disabled: { label: '已禁用', tone: 'bg-muted text-muted-foreground' },
}

/** 处置确认弹窗待办(记忆归档/技能归档共用, 判别联合) */
type PendingDispose =
  | { kind: 'memory'; item: AdminMemoryItem }
  | { kind: 'skill'; item: AdminPersonalSkillItem }

/**
 * 内容治理视图(M3): 用户记忆/个人技能跨用户总览与处置
 *
 * 治理视角与属主视角(/memories, /skills)的差异: 含 user_id 与 status,
 * 管理员可巡检全部用户沉淀的内容并处置(记忆归档=软删, 技能归档=同名指南失效)。
 * 列表为后端最近更新优先, 前端支持"仅生效中"过滤聚焦待治理项。
 */
export function ContentGovernance() {
  const [section, setSection] = useState<'memories' | 'skills'>('memories')
  const [memories, setMemories] = useState<AdminMemoryItem[]>([])
  const [skills, setSkills] = useState<AdminPersonalSkillItem[]>([])
  const [loading, setLoading] = useState(true)
  /** 仅看生效中(过滤已处置条目, 聚焦待治理项) */
  const [activeOnly, setActiveOnly] = useState(true)
  const [pendingDispose, setPendingDispose] = useState<PendingDispose | null>(null)
  const [disposing, setDisposing] = useState(false)

  const loadAll = useCallback(async (withFeedback = false) => {
    try {
      setLoading(true)
      // 双列表并行加载(总览接口轻量, 一次拉全供本地过滤)
      const request = Promise.all([
        adminApi.listAllMemories(),
        adminApi.listAllPersonalSkills(),
      ])
      const [memoryData, skillData] = withFeedback ? await withMinDuration(request) : await request
      setMemories(memoryData.memories || [])
      setSkills(skillData.skills || [])
      if (withFeedback) toast.success('已刷新')
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '加载治理数据失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 首次挂载拉取治理总览
    loadAll()
  }, [loadAll])

  const handleDispose = async () => {
    if (!pendingDispose) return
    setDisposing(true)
    try {
      if (pendingDispose.kind === 'memory') {
        await adminApi.archiveMemory(pendingDispose.item.memory_id)
        toast.success('记忆已归档')
      } else {
        await adminApi.archivePersonalSkill(pendingDispose.item.skill_id)
        toast.success('技能已归档')
      }
      setPendingDispose(null)
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '处置失败')
    } finally {
      setDisposing(false)
    }
  }

  const visibleMemories = activeOnly ? memories.filter((m) => m.status === 'active') : memories
  const visibleSkills = activeOnly ? skills.filter((s) => s.status === 'enabled') : skills

  const sectionOptions = [
    { value: 'memories' as const, label: `用户记忆 (${activeOnly ? visibleMemories.length : memories.length})` },
    { value: 'skills' as const, label: `个人技能 (${activeOnly ? visibleSkills.length : skills.length})` },
  ]

  return (
    <div className="flex flex-col gap-4 pb-6">
      {/* 工具栏: 分区切换 + 生效过滤 + 刷新 */}
      <div className="flex flex-wrap items-center gap-2">
        <SegmentedControl
          options={sectionOptions}
          value={section}
          onChange={setSection}
          ariaLabel="内容治理分区"
        />
        <label className="ml-auto flex cursor-pointer items-center gap-1.5 text-sm text-muted-foreground">
          <input
            type="checkbox"
            checked={activeOnly}
            onChange={(e) => setActiveOnly(e.target.checked)}
            className="size-3.5 cursor-pointer accent-primary"
          />
          仅生效中
        </label>
        <Button variant="outline" size="sm" onClick={() => void loadAll(true)} disabled={loading}>
          <RefreshCw className={`size-3.5 ${loading ? 'animate-spin motion-reduce:animate-none' : ''}`} />
          刷新
        </Button>
      </div>

      <RefreshableContent
        refreshing={loading && (memories.length > 0 || skills.length > 0)}
      >
        {loading && memories.length === 0 && skills.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">加载中…</p>
      ) : section === 'memories' ? (
        visibleMemories.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">暂无生效中的用户记忆</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {visibleMemories.map((m) => (
              <li key={m.memory_id} className="rounded-lg border bg-card px-4 py-3 flex items-start gap-3">
                <span className="mt-0.5 shrink-0 rounded-full bg-muted px-2.5 py-0.5 text-xs text-muted-foreground">
                  {MEMORY_CATEGORY_META[m.category]?.label ?? m.category}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm leading-relaxed break-words">{m.content}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    用户 {m.user_id.slice(0, 8)}… · {m.source_session_id ? '对话沉淀' : '手动添加'} ·{' '}
                    {m.updated_at ? new Date(m.updated_at).toLocaleString('zh-CN') : ''}
                  </p>
                </div>
                {!activeOnly && (
                  <Badge variant="secondary" className={`shrink-0 border-0 ${MEMORY_STATUS_META[m.status].tone}`}>
                    {MEMORY_STATUS_META[m.status].label}
                  </Badge>
                )}
                {m.status === 'active' && (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="shrink-0 text-destructive hover:text-destructive"
                    onClick={() => setPendingDispose({ kind: 'memory', item: m })}
                  >
                    <Archive className="size-3.5" />
                    归档
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )
      ) : visibleSkills.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">暂无生效中的个人技能</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {visibleSkills.map((s) => (
            <li key={s.skill_id} className="rounded-lg border bg-card px-4 py-3 flex items-start gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{s.name}</p>
                {s.description && (
                  <p className="mt-0.5 text-sm text-muted-foreground break-words">{s.description}</p>
                )}
                <p className="mt-1 text-xs text-muted-foreground">
                  用户 {s.user_id.slice(0, 8)}… · {s.source_session_id ? '对话沉淀' : '手动添加'} ·{' '}
                  {s.updated_at ? new Date(s.updated_at).toLocaleString('zh-CN') : ''}
                </p>
              </div>
              {!activeOnly && (
                <Badge variant="secondary" className={`shrink-0 border-0 ${PERSONAL_SKILL_STATUS_META[s.status].tone}`}>
                  {PERSONAL_SKILL_STATUS_META[s.status].label}
                </Badge>
              )}
              {s.status === 'enabled' && (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="shrink-0 text-destructive hover:text-destructive"
                    onClick={() => setPendingDispose({ kind: 'skill', item: s })}
                  >
                  <Ban className="size-3.5" />
                  归档
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      </RefreshableContent>

      <ConfirmDialog
        open={pendingDispose !== null}
        onOpenChange={(open) => !open && setPendingDispose(null)}
        description={
          pendingDispose?.kind === 'memory' ? (
            <>
              确定归档该记忆吗？归档后该用户的会话将不再注入或检索此内容。
              <br />
              <span className="text-xs">{pendingDispose.item.content}</span>
            </>
          ) : pendingDispose ? (
            <>
              确定归档该个人技能吗？归档后同名指南不再生效，命中时回退系统技能。
              <br />
              <span className="text-xs">{pendingDispose.item.name}</span>
            </>
          ) : null
        }
        loading={disposing}
        onConfirm={handleDispose}
      />
    </div>
  )
}
