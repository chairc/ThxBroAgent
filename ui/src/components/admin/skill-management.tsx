'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'
import { Briefcase, Globe2, History, Pencil, RefreshCw, Search, Server, UserRound } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { Switch } from '@/components/ui/switch'
import { MarkdownContent } from '@/components/markdown-content'
import { resolveSkillIcon, resolveSkillIconTone } from '@/components/skill-icon'
import { useAuth } from '@/providers/auth-provider'
import { adminApi } from '@/lib/api'
import { skillCenterApi, type SkillAssetItem, type SkillItem } from '@/lib/api/skill-center'
import { withMinDuration } from '@/lib/utils'
import type { SkillUsageStatItem } from '@/lib/api/types'

/** 技能作用域(与管理端四个纵向选项卡一致) */
type SkillScope = 'personal' | 'system' | 'public' | 'workspace'

/** 纵向选项卡配置 */
const SCOPE_TABS: {
  value: SkillScope
  label: string
  hint: string
  icon: typeof UserRound
}[] = [
  { value: 'personal', label: '个人技能', hint: '用户自建与对话沉淀，按属主隔离', icon: UserRound },
  { value: 'system', label: '系统技能', hint: '内置能力，全局生效，可启停与调整正文', icon: Server },
  { value: 'public', label: '公共技能', hint: '面向所有用户共享的技能', icon: Globe2 },
  { value: 'workspace', label: '工作空间技能', hint: '工作空间内共享的技能', icon: Briefcase },
]

const SOURCE_LABELS: Record<string, string> = {
  builtin: '内置',
  user_created: '自建',
  conversation_summary: '对话沉淀',
  imported: '导入',
}

const STATUS_LABELS: Record<string, string> = {
  draft: '草稿',
  published: '已发布',
  archived: '已归档',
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
  const { user } = useAuth()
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

  const activeTab = SCOPE_TABS.find((tab) => tab.value === scope) ?? SCOPE_TABS[0]

  const loadAll = useCallback(async (withFeedback = false) => {
    try {
      setLoading(true)
      const request = Promise.all([
        skillCenterApi.listSkills({ scope, page, page_size: PAGE_SIZE, q, sort: 'updated' }),
        adminApi.getCatalogSkillUsageStats(),
      ])
      const [skillData, statData] = withFeedback ? await withMinDuration(request) : await request
      setSkills(skillData.skills || [])
      setTotal(skillData.total || 0)
      setStats(statData.stats || [])
      if (withFeedback) toast.success('已刷新')
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '加载技能失败')
    } finally {
      setLoading(false)
    }
  }, [scope, page, q])

  // 搜索防抖: 输入变化后回到第 1 页
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setQ(query.trim())
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [query])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 作用域/页码/搜索变化时拉取对应页
    loadAll()
  }, [loadAll])

  const handleScopeChange = (next: SkillScope) => {
    if (next === scope) return
    setScope(next)
    setPage(1)
  }

  // D5: 系统技能由管理员治理；其余技能仅属主可修改，管理员不再代改他人内容
  const canManageSkill = (skill: Pick<SkillItem, 'scope' | 'owner_user_id'>) => {
    if (skill.scope === 'system') return true
    return Boolean(user) && skill.owner_user_id === user?.user_id
  }

  const handleToggle = async (skill: SkillItem) => {
    try {
      setToggling(skill.skill_id)
      await skillCenterApi.setEnabled(skill.skill_id, !skill.enabled)
      toast.success(`${skill.enabled ? '已停用' : '已启用'}「${skill.name}」`)
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '操作失败')
    } finally {
      setToggling(null)
    }
  }

  const handleOpenEdit = async (skill: SkillItem) => {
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
      toast.error(e instanceof Error ? e.message : '读取技能详情失败')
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
      toast.error(e instanceof Error ? e.message : '读取技能详情失败')
      setDetailTarget(null)
    } finally {
      setDetailLoading(false)
    }
  }

  const handleSaveEdit = async () => {
    if (!editing) return
    if (!editing.description.trim()) {
      toast.error('描述不能为空')
      return
    }
    if (!editing.content.trim()) {
      toast.error('正文不能为空')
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
      toast.success(`技能「${editing.name}」已更新（保存为新版本）`)
      setEditing(null)
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '保存失败')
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
      toast.error(e instanceof Error ? e.message : '读取版本历史失败')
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
      toast.error(e instanceof Error ? e.message : '读取版本内容失败')
    }
  }

  const handlePublish = async () => {
    if (!versionTarget?.skill_id) return
    try {
      await adminApi.publishSystemSkill(versionTarget.skill_id)
      toast.success(`已发布「${versionTarget.name}」`)
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '发布失败')
    }
  }

  const handleRollbackVersion = async (versionId: string) => {
    if (!versionTarget?.skill_id) return
    try {
      const result = await adminApi.rollbackSystemSkill(versionTarget.skill_id, versionId)
      toast.success(`已生成新版本 v${result.version_no}`)
      await adminApi.listSystemSkillVersions(versionTarget.skill_id).then((data) => setVersions(data.versions || []))
      await loadAll()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '回滚失败')
    }
  }

  const handleOpenReport = async () => {
    setReportLoading(true)
    try {
      setReport(await adminApi.getSkillImportReport())
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '读取迁移报告失败')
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

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 md:flex-row">
      {/* 纵向作用域选项卡 */}
      <nav
        aria-label="技能作用域"
        className="flex shrink-0 gap-1 overflow-x-auto md:w-40 md:flex-col md:overflow-visible"
      >
        {SCOPE_TABS.map((tab) => {
          const Icon = tab.icon
          const active = tab.value === scope
          return (
            <button
              key={tab.value}
              type="button"
              onClick={() => handleScopeChange(tab.value)}
              aria-current={active ? 'page' : undefined}
              className={`flex items-center gap-2 whitespace-nowrap rounded-md px-3 py-2 text-left text-sm transition-colors cursor-pointer ${
                active
                  ? 'bg-primary/10 font-medium text-primary'
                  : 'text-muted-foreground hover:bg-muted'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {tab.label}
            </button>
          )
        })}
      </nav>

      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-medium">{activeTab.label}</h3>
            <p className="mt-0.5 text-xs text-muted-foreground">{activeTab.hint}</p>
          </div>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" onClick={() => void handleOpenReport()} disabled={reportLoading}>
              导入报告
            </Button>
            <Button size="sm" variant="outline" onClick={() => void loadAll(true)} disabled={loading}>
              <RefreshCw className={`mr-1 h-4 w-4 ${loading ? 'animate-spin motion-reduce:animate-none' : ''}`} />
              刷新
            </Button>
          </div>
        </div>

        <div className="relative max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={`搜索${activeTab.label}名称/描述/分类`}
            className="pl-9"
          />
        </div>

        <RefreshableContent
          refreshing={loading && skills.length > 0}
          className="flex min-h-0 flex-1 flex-col"
          contentClassName="flex min-h-0 flex-1 flex-col"
        >
          {loading && skills.length === 0 ? (
            <div className="flex-1 py-16 text-center text-muted-foreground">加载中...</div>
          ) : skills.length === 0 ? (
            <div className="flex-1 py-16 text-center text-muted-foreground">
              <p>{q ? `未匹配到${activeTab.label}` : `暂无${activeTab.label}`}</p>
              <p className="mt-1 text-xs">
                {q ? '请调整关键词后重试' : '技能会随创建、导入或对话沉淀自动出现在这里'}
              </p>
            </div>
          ) : (
            <div ref={listScrollRef} className="min-h-0 flex-1 overflow-y-auto pb-1 pr-1">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {skills.map((skill) => {
                const stat = statOf(skill)
                const Icon = resolveSkillIcon(skill.name)
                return (
                  <div
                    key={skill.skill_id}
                    className="group flex flex-col rounded-lg border bg-card p-4 transition-shadow hover:shadow-sm"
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
                      title={`查看「${skill.name}」详情`}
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
                          {STATUS_LABELS[skill.status] || skill.status}
                        </span>
                      )}
                      {skill.source_type && (
                        <span className="rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                          {SOURCE_LABELS[skill.source_type] || skill.source_type}
                        </span>
                      )}
                      {!skill.enabled && (
                        <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-xs text-destructive">
                          已停用
                        </span>
                      )}
                      {skill.owner_user_id && (scope === 'personal' || scope === 'workspace') && (
                        <span
                          className="max-w-full truncate rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground"
                          title={`属主: ${skill.owner_user_id}`}
                        >
                          属主 {skill.owner_user_id.slice(0, 8)}
                        </span>
                      )}
                    </div>

                    {/* 底部: 使用统计 + 版本 + 编辑 */}
                    <div className="mt-auto flex items-center justify-between gap-2 pt-3">
                      <span className="truncate text-xs text-muted-foreground">
                        {stat && stat.uses > 0
                          ? `使用${stat.uses}次 · 成功率${Math.round(stat.tool_success_rate * 100)}%`
                          : `v${skill.current_version_no} · 暂无使用记录`}
                      </span>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => void handleOpenVersions(skill)}
                        className="h-7 shrink-0 cursor-pointer px-2"
                        title="版本历史"
                      >
                        <History className="mr-1 h-3.5 w-3.5" />
                        版本
                      </Button>
                      {canManageSkill(skill) && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void handleOpenEdit(skill)}
                          className="h-7 shrink-0 cursor-pointer px-2"
                        >
                          <Pencil className="mr-1 h-3.5 w-3.5" />
                          编辑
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
            aria-label="技能分页"
            className="flex shrink-0 items-center justify-center gap-3 border-t pt-3"
          >
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page <= 1}
              onClick={() => setPage(Math.max(1, page - 1))}
            >
              上一页
            </Button>
            <span className="text-sm text-muted-foreground">
              第 {page} / {totalPages} 页 (共 {total} 个)
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page >= totalPages}
              onClick={() => setPage(Math.min(totalPages, page + 1))}
            >
              下一页
            </Button>
          </nav>
        )}
      </div>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent className="flex max-h-[90vh] w-[calc(100vw-2rem)] flex-col p-4 sm:max-w-none sm:p-6 lg:w-1/2">
          <DialogHeader>
            <DialogTitle>编辑技能 - {editing?.name}</DialogTitle>
          </DialogHeader>
          {editLoading ? (
            <div className="flex h-[420px] items-center justify-center text-muted-foreground">
              读取技能详情...
            </div>
          ) : (
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto py-2 pr-1">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label>描述</Label>
                  <Input
                    value={editing?.description ?? ''}
                    maxLength={60}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, description: e.target.value } : prev))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>分类</Label>
                  <Input
                    value={editing?.category ?? ''}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, category: e.target.value } : prev))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>关键词（逗号分隔）</Label>
                  <Input
                    value={editing?.keywords ?? ''}
                    onChange={(e) =>
                      setEditing((prev) => (prev ? { ...prev, keywords: e.target.value } : prev))
                    }
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label>文件扩展名（逗号分隔）</Label>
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
                  <Label>SKILL.md 正文（Markdown 代码）</Label>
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
                  <Label>渲染预览</Label>
                  <div className="h-[240px] overflow-y-auto rounded border bg-muted/30 p-3 sm:h-[320px] lg:h-[420px]">
                    {editing?.content.trim() ? (
                      <MarkdownContent content={editing.content} />
                    ) : (
                      <p className="text-xs text-muted-foreground">（无内容）</p>
                    )}
                  </div>
                </div>
              </div>
              <p className="text-xs text-muted-foreground">
                {editing?.scope && `作用域: ${SCOPE_TABS.find((t) => t.value === editing.scope)?.label || editing.scope}；`}
                {editing?.ownerUserId && `属主: ${editing.ownerUserId}；`}
                保存会写入数据库并生成新版本，历史版本可在「版本」中查看与回滚。
              </p>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditing(null)}>
              取消
            </Button>
            <Button onClick={handleSaveEdit} disabled={saving || editLoading || !editing?.content.trim()}>
              {saving ? '保存中...' : '保存'}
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
            <p className="py-8 text-center text-sm text-muted-foreground">加载中...</p>
          ) : detail ? (
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto py-2 pr-1">
              <p className="text-sm text-muted-foreground">{detail.description || '（无描述）'}</p>
              <div className="flex flex-wrap gap-1.5 text-xs">
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {SCOPE_TABS.find((t) => t.value === detail.scope)?.label || detail.scope}
                </span>
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {SOURCE_LABELS[detail.source_type] || detail.source_type}
                </span>
                <span className="rounded bg-muted px-1.5 py-0.5">v{detail.current_version_no}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {STATUS_LABELS[detail.status] || detail.status}
                </span>
                <span className="rounded bg-muted px-1.5 py-0.5">
                  {detail.enabled ? '已启用' : '已停用'}
                </span>
                {detail.category && (
                  <span className="rounded bg-muted px-1.5 py-0.5">{detail.category}</span>
                )}
              </div>
              <dl className="grid grid-cols-1 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-2">
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">关键词：</dt>
                  <dd className="break-all">{detail.keywords?.length ? detail.keywords.join('、') : '—'}</dd>
                </div>
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">文件扩展名：</dt>
                  <dd className="break-all">
                    {detail.file_extensions?.length ? detail.file_extensions.join('、') : '—'}
                  </dd>
                </div>
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">属主：</dt>
                  <dd className="break-all font-mono">{detail.owner_user_id || '—'}</dd>
                </div>
                <div className="flex min-w-0 gap-1">
                  <dt className="shrink-0 text-muted-foreground">更新时间：</dt>
                  <dd>{detail.updated_at ? new Date(detail.updated_at).toLocaleString('zh-CN') : '—'}</dd>
                </div>
              </dl>
              <div>
                <p className="mb-1 text-sm font-medium">技能正文</p>
                <div className="max-h-[320px] overflow-y-auto rounded border bg-muted/30 p-3">
                  {detail.content ? (
                    <MarkdownContent content={detail.content} />
                  ) : (
                    <p className="text-xs text-muted-foreground">（无正文）</p>
                  )}
                </div>
              </div>
              {detailAssets.length > 0 && (
                <div>
                  <p className="mb-1 text-sm font-medium">资源清单（{detailAssets.length}）</p>
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {detailAssets.map((asset) => (
                      <li key={asset.relative_path} className="break-all font-mono">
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
              关闭
            </Button>
            {detail && canManageSkill(detail) && (
              <Button
                onClick={() => {
                  const target = detailTarget
                  setDetailTarget(null)
                  if (target) void handleOpenEdit(target)
                }}
              >
                编辑
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 版本历史 */}
      <Dialog open={versionTarget !== null} onOpenChange={(open) => !open && setVersionTarget(null)}>
        <DialogContent className="max-h-[85vh] max-w-[720px] flex flex-col">
          <DialogHeader>
            <DialogTitle>版本历史 - {versionTarget?.name}</DialogTitle>
          </DialogHeader>
          <div className="min-h-0 flex-1 space-y-2 overflow-y-auto py-2">
            {versionLoading ? (
              <p className="py-8 text-center text-sm text-muted-foreground">加载中...</p>
            ) : versions.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">暂无版本记录</p>
            ) : (
              versions.map((v) => (
                <div key={v.version_id} className="rounded-md border p-2 text-xs">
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
                    查看内容
                  </Button>
                  {versionTarget && canManageSkill(versionTarget) && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="mt-1 h-6 px-2 text-xs"
                      onClick={() => void handleRollbackVersion(v.version_id)}
                    >
                      设为当前版本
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
            <Button variant="outline" onClick={() => setVersionTarget(null)}>关闭</Button>
            {versionTarget && canManageSkill(versionTarget) && (
              <Button onClick={() => void handlePublish()}>发布当前技能</Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 迁移导入报告 */}
      <Dialog open={report !== null} onOpenChange={(open) => !open && setReport(null)}>
        <DialogContent className="max-h-[85vh] max-w-[820px] flex flex-col">
          <DialogHeader>
            <DialogTitle>技能迁移导入报告</DialogTitle>
          </DialogHeader>
          <pre className="min-h-0 flex-1 overflow-auto whitespace-pre-wrap break-words rounded bg-muted p-3 text-xs">
            {report ? JSON.stringify(report, null, 2) : ''}
          </pre>
          <DialogFooter>
            <Button variant="outline" onClick={() => setReport(null)}>关闭</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
