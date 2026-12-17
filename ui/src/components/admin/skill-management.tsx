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

import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { toast } from 'sonner'
import { Briefcase, Globe2, History, Pencil, Search, Server, UserRound } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { Switch } from '@/components/ui/switch'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { resolveSkillIcon, resolveSkillIconTone } from '@/components/skills/skill-icon'
import { useAuth } from '@/providers/auth-provider'
import { adminApi } from '@/lib/api'
import { skillCenterApi, type SkillAssetItem, type SkillItem } from '@/lib/api/skill-center'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { SkillUsageStatItem } from '@/lib/api/types'
import { cn } from '@/lib/utils'
import { useMotion } from '@/providers/motion-provider'
import { AdminSectionLayout, type AdminSectionTab } from './admin-section-layout'

/** 技能作用域(与管理端四个纵向选项卡一致) */
type SkillScope = 'personal' | 'system' | 'public' | 'workspace'

/** 纵向选项卡配置(标签文案按当前语言渲染) */
const SCOPE_TABS: {
  value: SkillScope
  labelKey: MessageKey
  hintKey: MessageKey
  icon: AdminSectionTab<SkillScope>['icon']
}[] = [
  {
    value: 'personal',
    labelKey: 'admin.skills.scope.personal.label',
    hintKey: 'admin.skills.scope.personal.hint',
    icon: UserRound,
  },
  {
    value: 'system',
    labelKey: 'admin.skills.scope.system.label',
    hintKey: 'admin.skills.scope.system.hint',
    icon: Server,
  },
  {
    value: 'public',
    labelKey: 'admin.skills.scope.public.label',
    hintKey: 'admin.skills.scope.public.hint',
    icon: Globe2,
  },
  {
    value: 'workspace',
    labelKey: 'admin.skills.scope.workspace.label',
    hintKey: 'admin.skills.scope.workspace.hint',
    icon: Briefcase,
  },
]

const SOURCE_LABEL_KEYS: Record<string, MessageKey> = {
  builtin: 'admin.skills.source.builtin',
  user_created: 'admin.skills.source.userCreated',
  conversation_summary: 'admin.skills.source.conversationSummary',
  imported: 'admin.skills.source.imported',
}

const STATUS_LABEL_KEYS: Record<string, MessageKey> = {
  draft: 'admin.skills.status.draft',
  published: 'admin.skills.status.published',
  archived: 'admin.skills.status.archived',
}

/** 编辑对话框状态(打开时按需拉取数据库中的正文) */
type EditingSkill = {
  skillId: string
  name: string
  scope: string
  ownerUserId: string
  description: string
  category: string
  keywords: string
  fileExtensions: string
  content: string
} | null

/** 逗号(含中文逗号)分隔文本 → 去重数组 */
function splitList(value: string): string[] {
  return Array.from(
    new Set(
      value
        .split(/[,，\n]/)
        .map((item) => item.trim())
        .filter(Boolean),
    ),
  )
}

/** 技能每页数量(4列网格下为3行) */
const PAGE_SIZE = 12

/**
 * 管理端技能管理: 按作用域(个人/系统/公共/工作空间)纵向选项卡切换
 *
 * - 列表走后端分页/搜索, 数据来自统一技能存储
 * - 编辑可修改描述/分类/关键词/扩展名与正文(左代码右渲染), 保存生成新版本
 * - 启停仅系统技能由管理员治理；个人/公共/工作空间技能仅属主可改
 */
export function SkillManagement() {
  const { t } = useI18n()
  const { user, can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.skill.read')
  const canWrite = can('admin.skill.write')
  const [scope, setScope] = useState<SkillScope>('personal')
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [stats, setStats] = useState<SkillUsageStatItem[]>([])
  const [loading, setLoading] = useState(true)
  const [toggling, setToggling] = useState<string | null>(null)
  const [editing, setEditing] = useState<EditingSkill>(null)
  const [editLoading, setEditLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [detailTarget, setDetailTarget] = useState<SkillItem | null>(null)
  const [detail, setDetail] = useState<SkillItem | null>(null)
  const [detailAssets, setDetailAssets] = useState<SkillAssetItem[]>([])
  const [detailLoading, setDetailLoading] = useState(false)
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const [query, setQuery] = useState('')
  const [q, setQ] = useState('')
  const [versionTarget, setVersionTarget] = useState<SkillItem | null>(null)
  const [versions, setVersions] = useState<Array<{
    version_id: string
    version_no: number
    change_note: string
    review_status: string
    created_at: string | null
  }>>([])
  const [versionLoading, setVersionLoading] = useState(false)
  const [versionContent, setVersionContent] = useState<Record<string, string>>({})
  const [report, setReport] = useState<Record<string, unknown> | null>(null)
  const [reportLoading, setReportLoading] = useState(false)

  const scopeTabs = useMemo<AdminSectionTab<SkillScope>[]>(
    () =>
      SCOPE_TABS.map((tab) => ({
        value: tab.value,
        label: t(tab.labelKey),
        hint: t(tab.hintKey),
        icon: tab.icon,
      })),
    [t],
  )
  const activeTab = scopeTabs.find((tab) => tab.value === scope) ?? scopeTabs[0]

  const sourceLabel = (value: string) => {
    const key = SOURCE_LABEL_KEYS[value]
    return key ? t(key) : value
  }

  const statusLabel = (value: string) => {
    const key = STATUS_LABEL_KEYS[value]
    return key ? t(key) : value
  }

  const loadAll = useCallback(async () => {
    if (!canRead) {
      setLoading(false)
      return
    }
    try {
      setLoading(true)
      const [skillData, statData] = await Promise.all([
        skillCenterApi.listSkills({ scope, page, page_size: PAGE_SIZE, q, sort: 'updated' }),
        adminApi.getCatalogSkillUsageStats(),
      ])
      setSkills(skillData.skills || [])
      setTotal(skillData.total || 0)
      setStats(statData.stats || [])
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.management.toast.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canRead, scope, page, q, t])

  /** 手动刷新: 数据加载与成功提示分离, 最短展示时长由 useRefresh 按动效开关决定 */
  const refreshAll = useCallback(async () => {
    await loadAll()
    toast.success(t('admin.skills.toast.refreshed'))
  }, [loadAll, t])

  const { refreshing, refresh } = useRefresh(refreshAll)

  // 搜索防抖: 输入变化后回到第 1 页
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setQ(query.trim())
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [query])

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 作用域/页码/搜索变化时拉取对应页
    loadAll()
  }, [canRead, loadAll])

  const handleScopeChange = (next: SkillScope) => {
    if (next === scope) return
    setScope(next)
    setPage(1)
  }

  // D5: 系统技能由管理员治理；其余技能仅属主可修改，管理员不再代改他人内容
  const canManageSkill = (skill: Pick<SkillItem, 'scope' | 'owner_user_id'>) => {
    if (!canWrite) return false
    if (skill.scope === 'system') return true
    return Boolean(user) && skill.owner_user_id === user?.user_id
  }

  const handleToggle = async (skill: SkillItem) => {
    if (!canWrite) return
    try {
      setToggling(skill.skill_id)
      await skillCenterApi.setEnabled(skill.skill_id, !skill.enabled)
      toast.success(t(skill.enabled ? 'admin.skills.management.toast.disabled' : 'admin.skills.management.toast.enabled', { name: skill.name }))
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.management.toast.actionFailed'))
    } finally {
      setToggling(null)
    }
  }

  const handleOpenEdit = async (skill: SkillItem) => {
    if (!canWrite) return
    try {
      setEditLoading(true)
      setEditing({
        skillId: skill.skill_id,
        name: skill.name,
        scope: skill.scope,
        ownerUserId: skill.owner_user_id || '',
        description: skill.description || '',
        category: skill.category || '',
        keywords: (skill.keywords || []).join(', '),
        fileExtensions: (skill.file_extensions || []).join(', '),
        content: '',
      })
      const data = await skillCenterApi.getSkill(skill.skill_id)
      setEditing({
        skillId: skill.skill_id,
        name: data.name,
        scope: data.scope,
        ownerUserId: data.owner_user_id || '',
        description: data.description || '',
        category: data.category || '',
        keywords: (data.keywords || []).join(', '),
        fileExtensions: (data.file_extensions || []).join(', '),
        content: data.content || '',
      })
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.management.toast.detailLoadFailed'))
      setEditing(null)
    } finally {
      setEditLoading(false)
    }
  }

  /** 查看详情: 标题点击触发, 拉取正文与资源清单 */
  const handleOpenDetail = async (skill: SkillItem) => {
    setDetailTarget(skill)
    setDetail(null)
    setDetailAssets([])
    setDetailLoading(true)
    try {
      const [data, assetData] = await Promise.all([
        skillCenterApi.getSkill(skill.skill_id),
        skillCenterApi
          .listAssets(skill.skill_id)
          .catch(() => ({ assets: [] as SkillAssetItem[], total: 0 })),
      ])
      setDetail(data)
      setDetailAssets(assetData.assets || [])
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.management.toast.detailLoadFailed'))
      setDetailTarget(null)
    } finally {
      setDetailLoading(false)
    }
  }

  const handleSaveEdit = async () => {
    if (!editing || !canWrite) return
    if (!editing.description.trim()) {
      toast.error(t('admin.skills.edit.toast.descriptionRequired'))
      return
    }
    if (!editing.content.trim()) {
      toast.error(t('admin.skills.edit.toast.contentRequired'))
      return
    }
    try {
      setSaving(true)
      await skillCenterApi.updateSkill(editing.skillId, {
        description: editing.description.trim(),
        category: editing.category.trim(),
        keywords: splitList(editing.keywords),
        file_extensions: splitList(editing.fileExtensions),
        content: editing.content,
        change_note: '管理端编辑技能',
      })
      toast.success(t('admin.skills.edit.toast.saved', { name: editing.name }))
      setEditing(null)
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.edit.toast.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const statOf = (skill: SkillItem): SkillUsageStatItem | undefined =>
    stats.find((s) => s.skill_id === skill.skill_id) ?? stats.find((s) => s.skill_name === skill.name)

  const handleOpenVersions = async (skill: SkillItem) => {
    setVersionTarget(skill)
    setVersions([])
    setVersionContent({})
    setVersionLoading(true)
    try {
      const data = await adminApi.listSystemSkillVersions(skill.skill_id)
      setVersions(data.versions || [])
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.versions.toast.loadFailed'))
    } finally {
      setVersionLoading(false)
    }
  }

  const handleViewVersion = async (versionId: string) => {
    if (!versionTarget?.skill_id || versionContent[versionId]) return
    try {
      const data = await adminApi.getSystemSkillVersion(versionTarget.skill_id, versionId)
      setVersionContent((prev) => ({ ...prev, [versionId]: data.content }))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.versions.toast.contentFailed'))
    }
  }

  const handlePublish = async () => {
    if (!versionTarget?.skill_id || !canWrite) return
    try {
      await adminApi.publishSystemSkill(versionTarget.skill_id)
      toast.success(t('admin.skills.versions.toast.published', { name: versionTarget.name }))
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.versions.toast.publishFailed'))
    }
  }

  const handleRollbackVersion = async (versionId: string) => {
    if (!versionTarget?.skill_id || !canWrite) return
    try {
      const result = await adminApi.rollbackSystemSkill(versionTarget.skill_id, versionId)
      toast.success(t('admin.skills.versions.toast.rolledBack', { version: result.version_no }))
      await adminApi.listSystemSkillVersions(versionTarget.skill_id).then((data) => setVersions(data.versions || []))
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.versions.toast.rollbackFailed'))
    }
  }

  const handleOpenReport = async () => {
    setReportLoading(true)
    try {
      setReport(await adminApi.getSkillImportReport())
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.report.toast.loadFailed'))
    } finally {
      setReportLoading(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  /** 数据缩减后页码越界时收敛到最后一页 */
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 分页数据缩减后的页码边界收敛
    if (page > totalPages) setPage(totalPages)
  }, [page, totalPages])

  /** 技能列表滚动容器: 仅列表区域滚动, 分页固定在底部 */
  const listScrollRef = useRef<HTMLDivElement>(null)

  // 切换页码后回到列表顶部, 避免停在上页的滚动位置
  useEffect(() => {
    listScrollRef.current?.scrollTo({ top: 0 })
  }, [page])

  if (!canRead) {
    return (
      <div className="py-16 text-center text-sm text-muted-foreground">
        {t('admin.skills.management.noReadPermission')}
      </div>
    )
  }

  return (
    <>
      <AdminSectionLayout
        ariaLabel={t('admin.skills.management.aria.scopeTabs')}
        tabs={scopeTabs}
        value={scope}
        onChange={handleScopeChange}
        actions={
          <>
            <Button size="sm" variant="outline" onClick={() => void handleOpenReport()} disabled={reportLoading}>
              {t('admin.skills.management.action.importReport')}
            </Button>
            <Button size="sm" variant="outline" onClick={() => void refresh()} disabled={loading || refreshing}>
              <RefreshIcon spinning={refreshing} className="mr-1 h-4 w-4" />
              {t('admin.skills.action.refresh')}
            </Button>
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative max-w-sm min-w-[180px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('admin.skills.management.searchPlaceholder', { label: activeTab.label })}
              className="pl-9"
            />
          </div>
          {!canWrite && (
            <span className="text-xs text-muted-foreground">
              {t('admin.skills.management.readonlyHint')}
            </span>
          )}
        </div>

        <RefreshableContent
          refreshing={refreshing && skills.length > 0}
          className="flex min-h-0 flex-1 flex-col"
          contentClassName="flex min-h-0 flex-1 flex-col"
        >
          {loading && skills.length === 0 ? (
            <div className="flex-1 py-16 text-center text-muted-foreground">{t('common.loading')}</div>
          ) : skills.length === 0 ? (
            <div className={cn('flex-1 py-16 text-center text-muted-foreground', motionEnabled && 'motion-fade-up')}>
              <p>
                {q
                  ? t('admin.skills.management.empty.noMatch', { label: activeTab.label })
                  : t('admin.skills.management.empty.none', { label: activeTab.label })}
              </p>
              <p className="mt-1 text-xs">
                {q
                  ? t('admin.skills.management.empty.adjustQuery')
                  : t('admin.skills.management.empty.hint')}
              </p>
            </div>
          ) : (
            <div ref={listScrollRef} className="min-h-0 flex-1 overflow-y-auto pb-1 pr-1">
              <div className={cn('grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4', motionEnabled && 'motion-fade-up')}>
              {skills.map((skill, index) => {
                const stat = statOf(skill)
                const Icon = resolveSkillIcon(skill.name)
                return (
                  <div
                    key={skill.skill_id}
                    className={cn(
                      'group flex flex-col rounded-lg border bg-card p-4 transition-shadow hover:shadow-sm',
                      motionEnabled && 'motion-list-item',
                    )}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    {/* 图标 + 名称 + 开关 */}
                    <div className="flex items-start justify-between gap-2">
                      <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${resolveSkillIconTone(skill.name)}`}>
                        <Icon className="h-5 w-5" />
                      </div>
                      {canManageSkill(skill) && (
                        <Switch
                          checked={skill.enabled}
                          disabled={toggling === skill.skill_id}
                          onCheckedChange={() => void handleToggle(skill)}
                        />
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleOpenDetail(skill)}
                      className="mt-3 cursor-pointer break-all text-left text-sm font-medium hover:text-primary hover:underline"
                      title={t('admin.skills.management.detailTitle', { name: skill.name })}
                    >
                      {skill.name}
                    </button>
                    <p className="mt-1 line-clamp-2 text-xs text-muted-foreground" title={skill.description}>
                      {skill.description}
                    </p>

                    {/* 状态徽标 */}
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      {skill.category && (
                        <span className="rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                          {skill.category}
                        </span>
                      )}
                      {skill.status !== 'published' && (
                        <span className="rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                          {statusLabel(skill.status)}
                        </span>
                      )}
                      {skill.source_type && (
                        <span className="rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                          {sourceLabel(skill.source_type)}
                        </span>
                      )}
                      {!skill.enabled && (
                        <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-xs text-destructive">
                          {t('admin.skills.status.disabled')}
                        </span>
                      )}
                      {skill.owner_user_id && (scope === 'personal' || scope === 'workspace') && (
                        <span
                          className="max-w-full truncate rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground"
                          title={t('admin.skills.management.owner.title', { owner: skill.owner_user_id })}
                        >
                          {t('admin.skills.management.owner.short', { id: skill.owner_user_id.slice(0, 8) })}
                        </span>
                      )}
                    </div>

                    {/* 底部: 使用统计 + 版本 + 编辑 */}
                    <div className="mt-auto flex items-center justify-between gap-2 pt-3">
                      <span className="truncate text-xs text-muted-foreground">
                        {stat && stat.uses > 0
                          ? t('admin.skills.management.usage', {
                              uses: stat.uses,
                              rate: Math.round(stat.tool_success_rate * 100),
                            })
                          : t('admin.skills.management.noUsage', { version: skill.current_version_no })}
                      </span>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => void handleOpenVersions(skill)}
                        className="h-7 shrink-0 cursor-pointer px-2"
                        title={t('admin.skills.management.action.versionsTitle')}
                      >
                        <History className="mr-1 h-3.5 w-3.5" />
                        {t('admin.skills.management.action.versions')}
                      </Button>
                      {canManageSkill(skill) && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void handleOpenEdit(skill)}
                          className="h-7 shrink-0 cursor-pointer px-2"
                        >
                          <Pencil className="mr-1 h-3.5 w-3.5" />
                          {t('admin.skills.management.action.edit')}
                        </Button>
                      )}
                    </div>
                  </div>
                )
              })}
              </div>
            </div>
          )}
        </RefreshableContent>

        {/* 分页固定在内容区底部: 不随技能卡片数量与列表滚动位置移动 */}
        {totalPages > 1 && (
          <nav
            aria-label={t('admin.skills.management.paginationAria')}
            className="flex shrink-0 items-center justify-center gap-3 border-t pt-3"
          >
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page <= 1}
              onClick={() => setPage(Math.max(1, page - 1))}
            >
              {t('admin.skills.pagination.prev')}
            </Button>
            <span className="text-sm text-muted-foreground">
              {t('admin.skills.pagination.page', { page, totalPages, total })}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page >= totalPages}
              onClick={() => setPage(Math.min(totalPages, page + 1))}
            >
              {t('admin.skills.pagination.next')}
            </Button>
          </nav>
        )}
      </AdminSectionLayout>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className="flex max-h-[90vh] w-[calc(100vw-2rem)] flex-col p-4 sm:max-w-none sm:p-6 lg:w-1/2">
          <DialogHeader>
            <DialogTitle>{t('admin.skills.edit.title', { name: editing?.name ?? '' })}</DialogTitle>
          </DialogHeader>
          {editLoading ? (
            <div className="flex h-[420px] items-center justify-center text-muted-foreground">
              {t('admin.skills.edit.loading')}
            </div>
          ) : (
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto py-2 pr-1">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label>{t('admin.skills.edit.description')}</Label>
                  <Input
                    value={editing?.description ?? ''}
                    maxLength={60}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, description: e.target.value } : prev))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>{t('admin.skills.edit.category')}</Label>
                  <Input
                    value={editing?.category ?? ''}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, category: e.target.value } : prev))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>{t('admin.skills.edit.keywords')}</Label>
                  <Input
                    value={editing?.keywords ?? ''}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, keywords: e.target.value } : prev))
                    }
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label>{t('admin.skills.edit.fileExtensions')}</Label>
                  <Input
                    value={editing?.fileExtensions ?? ''}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, fileExtensions: e.target.value } : prev))
                    }
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
                <div className="flex min-h-0 flex-col space-y-1.5">
                  <Label>{t('admin.skills.edit.content')}</Label>
                  <textarea
                    value={editing?.content ?? ''}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, content: e.target.value } : prev))
                    }
                    className="h-[240px] w-full resize-none rounded border bg-background p-3 font-mono text-xs outline-none sm:h-[320px] lg:h-[420px]"
                    spellCheck={false}
                  />
                </div>
                <div className="flex min-h-0 flex-col space-y-1.5">
                  <Label>{t('admin.skills.edit.preview')}</Label>
                  <div className="h-[240px] overflow-y-auto rounded border bg-muted/30 p-3 sm:h-[320px] lg:h-[420px]">
                    {editing?.content.trim() ? (
                      <MarkdownContent content={editing.content} />
                    ) : (
                      <p className="text-xs text-muted-foreground">{t('admin.skills.edit.noContent')}</p>
                    )}
                  </div>
                </div>
              </div>
              <p className="text-xs text-muted-foreground">
                {editing?.scope &&
                  t('admin.skills.edit.metaScope', {
                    scope:
                      scopeTabs.find((tab) => tab.value === editing.scope)?.label || editing.scope,
                  })}
                {editing?.ownerUserId && t('admin.skills.edit.metaOwner', { owner: editing.ownerUserId })}
                {t('admin.skills.edit.note')}
              </p>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditing(null)}>
              {t('common.cancel')}
            </Button>
            <Button onClick={handleSaveEdit} disabled={saving || editLoading || !editing?.content.trim()}>
              {saving ? t('admin.skills.edit.saving') : t('common.save')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 技能详情: 点击卡片标题打开 */}
      <Dialog open={detailTarget !== null} onOpenChange={(open) => !open && setDetailTarget(null)}>
        <DialogContent className="flex max-h-[85vh] w-[calc(100vw-2rem)] flex-col p-4 sm:max-w-[720px] sm:p-6">
          <DialogHeader>
            <DialogTitle className="break-all font-mono">{detailTarget?.name}</DialogTitle>
          </DialogHeader>
          {detailLoading ? (
            <p className="py-8 text-center text-sm text-muted-foreground">{t('common.loading')}</p>
          ) : detail ? (
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto py-2 pr-1">
              <p className="text-sm text-muted-foreground">
                {detail.description || t('admin.skills.common.noDescription')}
              </p>
              <div className="flex flex-wrap gap-1.5 text-xs">
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {scopeTabs.find((tab) => tab.value === detail.scope)?.label || detail.scope}
                </span>
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {sourceLabel(detail.source_type)}
                </span>
                <span className="rounded bg-muted px-1.5 py-0.5">v{detail.current_version_no}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {statusLabel(detail.status)}
                </span>
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {detail.enabled ? t('admin.skills.status.enabled') : t('admin.skills.status.disabled')}
                </span>
                {detail.category && (
                  <span className="rounded bg-muted px-1.5 py-0.5">{detail.category}</span>
                )}
              </div>
              <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-2">
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">{t('admin.skills.detail.keywords')}</dt>
                  <dd className="break-all">
                    {detail.keywords?.length
                      ? detail.keywords.join(t('admin.skills.detail.listSeparator'))
                      : '—'}
                  </dd>
                </div>
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">{t('admin.skills.detail.fileExtensions')}</dt>
                  <dd className="break-all">
                    {detail.file_extensions?.length
                      ? detail.file_extensions.join(t('admin.skills.detail.listSeparator'))
                      : '—'}
                  </dd>
                </div>
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">{t('admin.skills.detail.owner')}</dt>
                  <dd className="break-all font-mono">{detail.owner_user_id || '—'}</dd>
                </div>
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">{t('admin.skills.detail.updatedAt')}</dt>
                  <dd>{detail.updated_at ? new Date(detail.updated_at).toLocaleString('zh-CN') : '—'}</dd>
                </div>
              </dl>
              <div>
                <p className="mb-1 text-sm font-medium">{t('admin.skills.detail.contentTitle')}</p>
                <div className="max-h-[320px] overflow-y-auto rounded border bg-muted/30 p-3">
                  {detail.content ? (
                    <MarkdownContent content={detail.content} />
                  ) : (
                    <p className="text-xs text-muted-foreground">{t('admin.skills.detail.noContent')}</p>
                  )}
                </div>
              </div>
              {detailAssets.length > 0 && (
                <div>
                  <p className="mb-1 text-sm font-medium">
                    {t('admin.skills.detail.assets', { count: detailAssets.length })}
                  </p>
                  <ul className={cn('space-y-1 text-xs text-muted-foreground', motionEnabled && 'motion-fade-up')}>
                    {detailAssets.map((asset, index) => (
                      <li
                        key={asset.relative_path}
                        className={cn('break-all font-mono', motionEnabled && 'motion-list-item')}
                        style={
                          motionEnabled
                            ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                            : undefined
                        }
                      >
                        {asset.relative_path} · {asset.size_bytes} B
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDetailTarget(null)}>
              {t('admin.skills.action.close')}
            </Button>
            {detail && canManageSkill(detail) && (
              <Button
                onClick={() => {
                  const target = detailTarget
                  setDetailTarget(null)
                  if (target) void handleOpenEdit(target)
                }}
              >
                {t('admin.skills.management.action.edit')}
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 版本历史 */}
      <Dialog open={versionTarget !== null} onOpenChange={(open) => !open && setVersionTarget(null)}>
        <DialogContent className="max-h-[85vh] max-w-[720px] flex flex-col">
          <DialogHeader>
            <DialogTitle>{t('admin.skills.versions.title', { name: versionTarget?.name ?? '' })}</DialogTitle>
          </DialogHeader>
          <div className={cn('min-h-0 flex-1 space-y-2 overflow-y-auto py-2', motionEnabled && 'motion-fade-up')}>
            {versionLoading ? (
              <p className="py-8 text-center text-sm text-muted-foreground">{t('common.loading')}</p>
            ) : versions.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">{t('admin.skills.versions.empty')}</p>
            ) : (
              versions.map((v, index) => (
                <div
                  key={v.version_id}
                  className={cn('rounded-md border p-2 text-xs', motionEnabled && 'motion-list-item')}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">v{v.version_no}</span>
                    <span className="text-muted-foreground">
                      {v.created_at ? new Date(v.created_at).toLocaleString('zh-CN') : ''}
                    </span>
                  </div>
                  <p className="mt-0.5 text-muted-foreground">{v.change_note || '—'}</p>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="mt-1 h-6 px-2 text-xs"
                    onClick={() => void handleViewVersion(v.version_id)}
                  >
                    {t('admin.skills.versions.viewContent')}
                  </Button>
                  {versionTarget && canManageSkill(versionTarget) && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="mt-1 h-6 px-2 text-xs"
                      onClick={() => void handleRollbackVersion(v.version_id)}
                    >
                      {t('admin.skills.versions.setCurrent')}
                    </Button>
                  )}
                  {versionContent[v.version_id] && (
                    <pre className="mt-2 max-h-56 overflow-y-auto whitespace-pre-wrap break-words rounded bg-muted p-2 text-xs">
                      {versionContent[v.version_id]}
                    </pre>
                  )}
                </div>
              ))
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setVersionTarget(null)}>
              {t('admin.skills.action.close')}
            </Button>
            {versionTarget && canManageSkill(versionTarget) && (
              <Button onClick={() => void handlePublish()}>{t('admin.skills.versions.publish')}</Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 迁移导入报告 */}
      <Dialog open={report !== null} onOpenChange={(open) => !open && setReport(null)}>
        <DialogContent className="max-h-[85vh] max-w-[820px] flex flex-col">
          <DialogHeader>
            <DialogTitle>{t('admin.skills.report.title')}</DialogTitle>
          </DialogHeader>
          <pre className="min-h-0 flex-1 overflow-auto whitespace-pre-wrap break-words rounded bg-muted p-3 text-xs">
            {report ? JSON.stringify(report, null, 2) : ''}
          </pre>
          <DialogFooter>
            <Button variant="outline" onClick={() => setReport(null)}>
              {t('admin.skills.action.close')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
