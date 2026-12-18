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

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { toast } from 'sonner'
import { Archive, Ban } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { DataPagination } from '@/components/ui/data-pagination'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { adminApi } from '@/lib/api'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { playContentEnter } from '@/lib/ui/motion-transition'
import { cn } from '@/lib/utils'
import type { MessageKey } from '@/i18n/types'
import { memoryCategoryLabel } from '@/lib/api/memory'
import type { AdminMemoryItem, AdminPersonalSkillItem } from '@/lib/api/types'

/** 记忆状态展示(与后端 user_memories.status 对齐) */
export const MEMORY_STATUS_META: Record<AdminMemoryItem['status'], { labelKey: MessageKey; tone: string }> = {
  active: { labelKey: 'admin.skills.governance.memoryStatus.active', tone: 'bg-success-500/10 text-success-600' },
  archived: { labelKey: 'admin.skills.governance.memoryStatus.archived', tone: 'bg-muted text-muted-foreground' },
}

/** 技能状态展示(与后端 personal skill status 对齐) */
export const PERSONAL_SKILL_STATUS_META: Record<AdminPersonalSkillItem['status'], { labelKey: MessageKey; tone: string }> = {
  enabled: { labelKey: 'admin.skills.governance.skillStatus.enabled', tone: 'bg-success-500/10 text-success-600' },
  disabled: { labelKey: 'admin.skills.governance.skillStatus.disabled', tone: 'bg-muted text-muted-foreground' },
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
  const { t } = useI18n()
  const { can } = useAuth()
  const canRead = can('admin.content.governance.read')
  const canWrite = can('admin.content.governance.write')
  const [section, setSection] = useState<'memories' | 'skills'>('memories')
  const [memories, setMemories] = useState<AdminMemoryItem[]>([])
  const [skills, setSkills] = useState<AdminPersonalSkillItem[]>([])
  const [memoryPage, setMemoryPage] = useState(1)
  const [skillPage, setSkillPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [memoryTotal, setMemoryTotal] = useState(0)
  const [skillTotal, setSkillTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  /** 仅看生效中(过滤已处置条目, 聚焦待治理项) */
  const [activeOnly, setActiveOnly] = useState(true)
  const [pendingDispose, setPendingDispose] = useState<PendingDispose | null>(null)
  const [disposing, setDisposing] = useState(false)
  const { enabled: motionEnabled } = useMotion()
  /** 分区内容容器: 切换记忆 / 技能时播放入场过渡 */
  const contentRef = useRef<HTMLDivElement>(null)
  /** 上一次分区取值: 首次挂载不播放 */
  const previousSectionRef = useRef(section)

  // 分区切换动效: 与内页左侧标签共用同一入场过渡, 保持管理台动效一致
  useEffect(() => {
    if (previousSectionRef.current === section) return
    previousSectionRef.current = section
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [section, motionEnabled])

  const loadAll = useCallback(async () => {
    if (!canRead) {
      setLoading(false)
      return
    }
    try {
      setLoading(true)
      // 双列表并行加载(均为后台分页与后台生效过滤)
      const [memoryData, skillData] = await Promise.all([
        adminApi.listAllMemories({ page: memoryPage, page_size: pageSize, active_only: activeOnly }),
        adminApi.listAllPersonalSkills({ page: skillPage, page_size: pageSize, active_only: activeOnly }),
      ])
      setMemories(memoryData.memories || [])
      setSkills(skillData.skills || [])
      setMemoryTotal(memoryData.pagination?.total ?? memoryData.total ?? 0)
      setSkillTotal(skillData.pagination?.total ?? skillData.total ?? 0)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.governance.toast.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [activeOnly, canRead, memoryPage, pageSize, skillPage, t])

  /** 手动刷新: 数据加载与成功提示分离, 最短展示时长由 useRefresh 按动效开关决定 */
  const refreshAll = useCallback(async () => {
    await loadAll()
    toast.success(t('admin.skills.toast.refreshed'))
  }, [loadAll, t])

  const { refreshing, refresh } = useRefresh(refreshAll)

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 首次挂载拉取治理总览
    loadAll()
  }, [canRead, loadAll])

  const handleDispose = async () => {
    if (!pendingDispose || !canWrite) return
    setDisposing(true)
    try {
      if (pendingDispose.kind === 'memory') {
        await adminApi.archiveMemory(pendingDispose.item.memory_id)
        toast.success(t('admin.skills.governance.toast.memoryArchived'))
      } else {
        await adminApi.archivePersonalSkill(pendingDispose.item.skill_id)
        toast.success(t('admin.skills.governance.toast.skillArchived'))
      }
      setPendingDispose(null)
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.governance.toast.disposeFailed'))
    } finally {
      setDisposing(false)
    }
  }

  if (!canRead) {
    return (
      <div className="flex flex-col gap-4 pb-6">
        <p className="py-10 text-center text-sm text-muted-foreground">
          {t('admin.skills.governance.noReadPermission')}
        </p>
      </div>
    )
  }

  const visibleMemories = memories
  const visibleSkills = skills

  const sectionOptions = [
    {
      value: 'memories' as const,
      label: t('admin.skills.governance.section.memories', {
        count: memoryTotal,
      }),
    },
    {
      value: 'skills' as const,
      label: t('admin.skills.governance.section.skills', {
        count: skillTotal,
      }),
    },
  ]

  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      {/* 工具栏: 分区切换 + 生效过滤 + 刷新 */}
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        <SegmentedControl
          options={sectionOptions}
          value={section}
          onChange={setSection}
          ariaLabel={t('admin.skills.governance.aria.sections')}
        />
        <label className="ml-auto flex cursor-pointer items-center gap-1.5 text-sm text-muted-foreground">
          <input
            type="checkbox"
            checked={activeOnly}
            onChange={(e) => {
              setActiveOnly(e.target.checked)
              setMemoryPage(1)
              setSkillPage(1)
            }}
            className="size-3.5 cursor-pointer accent-primary"
          />
          {t('admin.skills.governance.filter.activeOnly')}
        </label>
        <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading || refreshing}>
          <RefreshIcon spinning={refreshing} className="size-3.5" />
          {t('admin.skills.action.refresh')}
        </Button>
        {!canWrite && (
          <span className="text-xs text-muted-foreground">
            {t('admin.skills.governance.readonlyHint')}
          </span>
        )}
      </div>

      {/* 分区内容: 切换记忆 / 技能时整块入场, 与内页左侧标签动效一致; 仅此区域滚动, 分页固定在底部 */}
      <div ref={contentRef} className="flex min-h-0 flex-1 flex-col">
        <RefreshableContent
          refreshing={refreshing && (memories.length > 0 || skills.length > 0)}
          className="min-h-0 flex-1"
          contentClassName="h-full overflow-y-auto pb-1 pr-1"
        >
          {loading && memories.length === 0 && skills.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">{t('admin.skills.governance.loading')}</p>
        ) : section === 'memories' ? (
          visibleMemories.length === 0 ? (
            <p className={cn('py-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.skills.governance.empty.memories')}</p>
          ) : (
            <ul className={cn('flex flex-col gap-2', motionEnabled && 'motion-fade-up')}>
              {visibleMemories.map((m, index) => (
                <li
                  key={m.memory_id}
                  className={cn('rounded-lg border bg-card px-4 py-3 flex items-start gap-3', motionEnabled && 'motion-list-item')}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <span className="mt-0.5 shrink-0 rounded-full bg-muted px-2.5 py-0.5 text-xs text-muted-foreground">
                    {memoryCategoryLabel(m.category)}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm leading-relaxed break-words">{m.content}</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {t('admin.skills.governance.userLine', {
                        id: m.user_id.slice(0, 8),
                        source: m.source_session_id
                          ? t('admin.skills.source.conversationSummary')
                          : t('admin.skills.governance.source.manual'),
                        time: m.updated_at ? new Date(m.updated_at).toLocaleString('zh-CN') : '',
                      })}
                    </p>
                  </div>
                  {!activeOnly && (
                    <Badge variant="secondary" className={`shrink-0 border-0 ${MEMORY_STATUS_META[m.status].tone}`}>
                      {t(MEMORY_STATUS_META[m.status].labelKey)}
                    </Badge>
                  )}
                  {m.status === 'active' && canWrite && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="shrink-0 text-destructive hover:text-destructive"
                      onClick={() => setPendingDispose({ kind: 'memory', item: m })}
                    >
                      <Archive className="size-3.5" />
                      {t('admin.skills.governance.action.archive')}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )
        ) : visibleSkills.length === 0 ? (
          <p className={cn('py-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>{t('admin.skills.governance.empty.skills')}</p>
        ) : (
          <ul className={cn('flex flex-col gap-2', motionEnabled && 'motion-fade-up')}>
            {visibleSkills.map((s, index) => (
              <li
                key={s.skill_id}
                className={cn('rounded-lg border bg-card px-4 py-3 flex items-start gap-3', motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{s.name}</p>
                  {s.description && (
                    <p className="mt-0.5 text-sm text-muted-foreground break-words">{s.description}</p>
                  )}
                  <p className="mt-1 text-xs text-muted-foreground">
                    {t('admin.skills.governance.userLine', {
                      id: s.user_id.slice(0, 8),
                      source: s.source_session_id
                        ? t('admin.skills.source.conversationSummary')
                        : t('admin.skills.governance.source.manual'),
                      time: s.updated_at ? new Date(s.updated_at).toLocaleString('zh-CN') : '',
                    })}
                  </p>
                </div>
                {!activeOnly && (
                  <Badge variant="secondary" className={`shrink-0 border-0 ${PERSONAL_SKILL_STATUS_META[s.status].tone}`}>
                    {t(PERSONAL_SKILL_STATUS_META[s.status].labelKey)}
                  </Badge>
                )}
                {s.status === 'enabled' && canWrite && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="shrink-0 text-destructive hover:text-destructive"
                      onClick={() => setPendingDispose({ kind: 'skill', item: s })}
                    >
                    <Ban className="size-3.5" />
                    {t('admin.skills.governance.action.archive')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
        </RefreshableContent>
      </div>

      <DataPagination
        page={section === 'memories' ? memoryPage : skillPage}
        pageSize={pageSize}
        total={section === 'memories' ? memoryTotal : skillTotal}
        loading={loading}
        className="shrink-0"
        onPageChange={(nextPage) => {
          if (section === 'memories') setMemoryPage(nextPage)
          else setSkillPage(nextPage)
        }}
        onPageSizeChange={(nextSize) => {
          setPageSize(nextSize)
          setMemoryPage(1)
          setSkillPage(1)
        }}
      />

      <ConfirmDialog
        open={pendingDispose !== null}
        onOpenChange={(open) => !open && setPendingDispose(null)}
        description={
          pendingDispose?.kind === 'memory' ? (
            <>
              {t('admin.skills.governance.confirm.memory')}
              <br />
              <span className="text-xs">{pendingDispose.item.content}</span>
            </>
          ) : pendingDispose ? (
            <>
              {t('admin.skills.governance.confirm.skill')}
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
