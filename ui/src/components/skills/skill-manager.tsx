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
import {
  Download,
  PackagePlus,
  Pencil,
  Plus,
  Search,
  Star,
  Trash2,
  Upload,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { PageHeader } from '@/components/ui/page-header'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { Textarea } from '@/components/ui/textarea'
import { resolveSkillIcon, resolveSkillIconTone } from '@/components/skills/skill-icon'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { AssetNoPermission, AssetReadonlyHint } from '@/components/asset-permission-gate'
import { useMotion } from '@/providers/motion-provider'
import {
  skillCenterApi,
  type PackageParseResult,
  type SkillAssetItem,
  type SkillItem,
  type SkillVersionItem,
} from '@/lib/api/skill-center'

/**
 * 技能名规范(agentskills.io标准, 与后端skill_spec校验器对齐):
 * 小写字母/数字/连字符, 以字母或数字开头, ≤64字符
 */
export const SKILL_NAME_PATTERN = /^[a-z0-9][a-z0-9-]*$/

type TabKey = 'all' | 'created' | 'installed' | 'favorites'

type FormState = {
  mode: 'create' | 'edit'
  skillId?: string
  name: string
  description: string
  content: string
  category: string
  tags: string
}

const EMPTY_FORM: FormState = {
  mode: 'create', name: '', description: '', content: '', category: '', tags: '',
}

/** 服务端分页大小(3列网格下为4行) */
const PAGE_SIZE = 12

/**
 * 技能中心: 统一管理系统技能、个人技能、已安装与收藏
 *
 * - 列表支持关键词搜索与来源/类型筛选
 * - 详情展示版本历史与资源清单
 * - 安装/收藏为用户级状态; 个人技能可编辑/删除(新增版本, 不覆盖历史)
 * - 上传技能包先解析校验, 用户确认后再保存; 不自动执行脚本
 */
export function SkillManager() {
  const { enabled: motionEnabled } = useMotion()
  const { t } = useI18n()
  const [tab, setTab] = useState<TabKey>('all')
  const { user } = useAuth()
  const { canRead, canWrite } = useAssetPermission('asset.skill.read', 'asset.skill.write')
  const [q, setQ] = useState('')
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [page, setPage] = useState(0)
  const [total, setTotal] = useState(0)
  const [busyId, setBusyId] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const sentinelRef = useRef<HTMLDivElement>(null)
  // 请求代次: tab/搜索变化后忽略旧响应, 避免分页结果串页
  const generationRef = useRef(0)

  const [detail, setDetail] = useState<{
    skill: SkillItem
    versions: SkillVersionItem[]
    assets: SkillAssetItem[]
  } | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailVersionContent, setDetailVersionContent] = useState<Record<string, string>>({})

  const [form, setForm] = useState<FormState | null>(null)
  const [saving, setSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<SkillItem | null>(null)
  const [deleting, setDeleting] = useState(false)
  /** 待提交公开审核的技能(非null时显示确认弹窗) */
  const [pendingReview, setPendingReview] = useState<SkillItem | null>(null)
  const [reviewSubmitting, setReviewSubmitting] = useState(false)

  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploadFiles, setUploadFiles] = useState<File[]>([])
  const [parsed, setParsed] = useState<PackageParseResult | null>(null)
  const [parsing, setParsing] = useState(false)
  const [uploadSaving, setUploadSaving] = useState(false)
  const uploadInputRef = useRef<HTMLInputElement>(null)
  const uploadDirRef = useRef<HTMLInputElement>(null)

  /** 拉取指定页(服务端分页); replace=true 用于切换页签/搜索 */
  const fetchPage = useCallback(async (targetPage: number, replace: boolean, generation: number) => {
    if (!canRead) return
    try {
      if (replace) setLoading(true)
      else setLoadingMore(true)
      const params = { q: q.trim(), page: targetPage, page_size: PAGE_SIZE, sort: 'updated' as const }
      const data = tab === 'all'
        // 技能中心不展示已停用技能(治理入口在管理端技能管理页)
        ? await skillCenterApi.listSkills({ ...params, include_disabled: false })
        : await skillCenterApi.listMine(tab, params)
      if (generation !== generationRef.current) return
      const next = data.skills || []
      setSkills((prev) => {
        if (replace) return next
        const seen = new Set(prev.map((s) => s.skill_id))
        return [...prev, ...next.filter((s) => !seen.has(s.skill_id))]
      })
      setPage(targetPage)
      setTotal(data.total || 0)
    } catch (e) {
      if (generation === generationRef.current) {
        toast.error(e instanceof Error ? e.message : t('skills.manager.toast.loadFailed'))
      }
    } finally {
      if (generation === generationRef.current) {
        setLoading(false)
        setLoadingMore(false)
      }
    }
  }, [canRead, tab, q, t])

  // 页签/搜索变化: 防抖后从第 1 页重新加载
  useEffect(() => {
    if (!canRead) return undefined
    const generation = ++generationRef.current
    const timer = window.setTimeout(() => {
      setSkills([])
      setPage(0)
      setTotal(0)
      void fetchPage(1, true, generation)
    }, 250)
    return () => window.clearTimeout(timer)
  }, [canRead, tab, q, fetchPage])

  /** 静默重载第 1 页(增删改后调用, 不触发刷新动效) */
  const reloadList = useCallback(() => {
    const generation = ++generationRef.current
    setSkills([])
    setPage(0)
    setTotal(0)
    void fetchPage(1, true, generation)
  }, [fetchPage])

  /** 手动刷新: 保留当前列表并在其上展示刷新反馈, 成功后直接替换 */
  const refreshList = useCallback(async () => {
    const generation = ++generationRef.current
    await fetchPage(1, true, generation)
  }, [fetchPage])

  const { refreshing, refresh } = useRefresh(refreshList)

  const hasMore = skills.length < total

  const loadMore = useCallback(() => {
    if (loading || loadingMore || !hasMore) return
    void fetchPage(page + 1, false, generationRef.current)
  }, [fetchPage, hasMore, loading, loadingMore, page])

  // 滑动懒加载: 哨兵进入滚动容器可视区时加载下一页
  useEffect(() => {
    if (!canRead) return
    const root = scrollRef.current
    const target = sentinelRef.current
    if (!root || !target || !hasMore) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) loadMore()
      },
      { root, rootMargin: '240px 0px' },
    )
    observer.observe(target)
    return () => observer.disconnect()
  }, [canRead, hasMore, loadMore, skills.length])

  const openDetail = async (skill: SkillItem) => {
    setDetailLoading(true)
    setDetail({ skill, versions: [], assets: [] })
    try {
      const [full, versions, assets] = await Promise.all([
        skillCenterApi.getSkill(skill.skill_id),
        skillCenterApi.listVersions(skill.skill_id),
        skillCenterApi.listAssets(skill.skill_id),
      ])
      setDetail({ skill: full, versions: versions.versions || [], assets: assets.assets || [] })
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.detailLoadFailed'))
    } finally {
      setDetailLoading(false)
    }
  }

  const toggleInstall = async (skill: SkillItem) => {
    if (!canWrite) return
    setBusyId(skill.skill_id)
    try {
      if (skill.state.installed) {
        await skillCenterApi.uninstall(skill.skill_id)
        toast.success(t('skills.manager.toast.uninstalled', { name: skill.name }))
      } else {
        await skillCenterApi.install(skill.skill_id)
        toast.success(t('skills.manager.toast.installed', { name: skill.name }))
      }
      reloadList()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.actionFailed'))
    } finally {
      setBusyId(null)
    }
  }

  const toggleFavorite = async (skill: SkillItem) => {
    if (!canWrite) return
    setBusyId(skill.skill_id)
    try {
      if (skill.state.favorite) {
        await skillCenterApi.unfavorite(skill.skill_id)
      } else {
        await skillCenterApi.favorite(skill.skill_id)
      }
      reloadList()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.actionFailed'))
    } finally {
      setBusyId(null)
    }
  }

  const openCreate = () => {
    if (!canWrite) return
    setForm({ ...EMPTY_FORM })
  }

  const openEdit = async (skill: SkillItem) => {
    if (!canWrite) return
    let full = skill
    if (!full.content) {
      try {
        full = await skillCenterApi.getSkill(skill.skill_id)
      } catch {
        // 读取正文失败时仍可基于列表信息编辑描述
      }
    }
    setDetail(null)
    setForm({
      mode: 'edit',
      skillId: full.skill_id,
      name: full.name,
      description: full.description,
      content: full.content || '',
      category: full.category,
      tags: (full.tags || []).join(','),
    })
  }

  const submitForm = async () => {
    if (!canWrite || !form) return
    if (!SKILL_NAME_PATTERN.test(form.name.trim())) {
      toast.error(t('skills.manager.toast.invalidName'))
      return
    }
    if (!form.description.trim()) {
      toast.error(t('skills.manager.toast.descriptionRequired'))
      return
    }
    if (!form.content.trim()) {
      toast.error(t('skills.manager.toast.contentRequired'))
      return
    }
    setSaving(true)
    try {
      const tags = form.tags.split(',').map((t) => t.trim()).filter(Boolean)
      if (form.mode === 'create') {
        await skillCenterApi.createSkill({
          name: form.name.trim(),
          description: form.description.trim(),
          content: form.content.trim(),
          category: form.category.trim(),
          tags,
        })
        toast.success(t('skills.manager.toast.created'))
      } else if (form.skillId) {
        await skillCenterApi.updateSkill(form.skillId, {
          description: form.description.trim(),
          content: form.content.trim(),
          category: form.category.trim(),
          tags,
          change_note: '用户编辑技能',
        })
        toast.success(t('skills.manager.toast.savedNewVersion'))
      }
      setForm(null)
      reloadList()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!canWrite || !pendingDelete) return
    setDeleting(true)
    try {
      await skillCenterApi.deleteSkill(pendingDelete.skill_id)
      toast.success(t('skills.manager.toast.archived'))
      setPendingDelete(null)
      setDetail(null)
      reloadList()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.deleteFailed'))
    } finally {
      setDeleting(false)
    }
  }

  /** 提交公开审核: 通过后其他人可见; 审核期间仅本人可见, 不要重复提交 */
  const handleSubmitReview = async () => {
    if (!canWrite || !pendingReview) return
    setReviewSubmitting(true)
    try {
      await skillCenterApi.submitReview(pendingReview.skill_id)
      toast.success(t('skills.manager.toast.reviewSubmitted'))
      setPendingReview(null)
      setDetail(null)
      reloadList()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.reviewSubmitFailed'))
    } finally {
      setReviewSubmitting(false)
    }
  }

  const handlePickFiles = async (files: File[]) => {
    if (!canWrite || files.length === 0) return
    setUploadFiles(files)
    setParsed(null)
    setParsing(true)
    try {
      const result = await skillCenterApi.parsePackage(files)
      setParsed(result)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.packageParseFailed'))
    } finally {
      setParsing(false)
    }
  }

  const handleSavePackage = async () => {
    if (!canWrite || !parsed?.valid) return
    setUploadSaving(true)
    try {
      await skillCenterApi.savePackage(uploadFiles)
      toast.success(t('skills.manager.toast.packageSaved'))
      setUploadOpen(false)
      setUploadFiles([])
      setParsed(null)
      setTab('created')
      reloadList()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.saveFailed'))
    } finally {
      setUploadSaving(false)
    }
  }

  const loadVersionContent = async (skillId: string, versionId: string) => {
    if (detailVersionContent[versionId]) return
    try {
      const version = await skillCenterApi.getVersion(skillId, versionId)
      setDetailVersionContent((prev) => ({ ...prev, [versionId]: version.content || version.body || '' }))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.versionLoadFailed'))
    }
  }

  const handleRollback = async (versionId: string) => {
    if (!canWrite || !detail) return
    try {
      await skillCenterApi.rollback(detail.skill.skill_id, versionId)
      toast.success(t('skills.manager.toast.rollbackSuccess'))
      await openDetail(detail.skill)
      reloadList()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('skills.manager.toast.rollbackFailed'))
    }
  }

  // D5: 个人技能仅属主可编辑；管理员查看他人技能时不展示修改入口
  const canManage = (skill: SkillItem) =>
    skill.scope !== 'system'
    && skill.scope !== 'public'
    && Boolean(user)
    && skill.owner_user_id === user?.user_id

  /** 页签文案(随语言切换重建) */
  const tabs = useMemo(
    () => [
      { key: 'all' as const, label: t('skills.manager.tab.all') },
      { key: 'created' as const, label: t('skills.manager.tab.created') },
      { key: 'installed' as const, label: t('skills.manager.tab.installed') },
      { key: 'favorites' as const, label: t('skills.manager.tab.favorites') },
    ],
    [t],
  )

  const sourceLabels = useMemo<Record<string, string>>(() => ({
    builtin: t('skills.manager.source.builtin'),
    user_created: t('skills.manager.source.userCreated'),
    conversation_summary: t('skills.manager.source.conversationSummary'),
    imported: t('skills.manager.source.imported'),
  }), [t])

  const scopeLabels = useMemo<Record<string, string>>(() => ({
    system: t('skills.manager.scope.system'),
    personal: t('skills.manager.scope.personal'),
    public: t('skills.manager.scope.public'),
    workspace: t('skills.manager.scope.workspace'),
  }), [t])

  /** 公开审核状态文案(个人技能默认 draft, 提交后 pending, 通过 approved, 驳回 rejected) */
  const reviewStatusLabels = useMemo<Record<string, string>>(() => ({
    draft: t('skills.manager.reviewStatus.draft'),
    pending: t('skills.manager.reviewStatus.pending'),
    approved: t('skills.manager.reviewStatus.approved'),
    rejected: t('skills.manager.reviewStatus.rejected'),
  }), [t])

  const statsLabel = useMemo(() => (skill: SkillItem) => {
    const { installs, favorites, uses } = skill.stats
    return t('skills.manager.stats', { installs, favorites, uses })
  }, [t])

  if (!canRead) {
    return <AssetNoPermission />
  }

  return (
    <div className="flex h-full flex-col">
      <PageHeader
        title={t('skills.manager.title')}
        description={t('skills.manager.description')}
      />

      {!canWrite && <AssetReadonlyHint className="mx-6 mt-3" />}

      <section className="shrink-0 px-6 pt-4 pb-4">
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {tabs.map((item) => (
              <Button
                key={item.key}
                size="sm"
                variant={tab === item.key ? 'default' : 'outline'}
                onClick={() => setTab(item.key)}
              >
                {item.label}
              </Button>
            ))}
            <div className="ml-auto flex items-center gap-2">
              {canWrite && (
                <>
                  <Button size="sm" variant="outline" onClick={() => setUploadOpen(true)}>
                    <Upload className="mr-1 h-4 w-4" /> {t('skills.manager.action.uploadPackage')}
                  </Button>
                  <Button size="sm" onClick={openCreate}>
                    <Plus className="mr-1 h-4 w-4" /> {t('skills.manager.action.newSkill')}
                  </Button>
                </>
              )}
              <Button size="sm" variant="ghost" onClick={() => void refresh()} disabled={loading || refreshing}>
                <RefreshIcon spinning={refreshing} className="h-4 w-4" />
              </Button>
            </div>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={t('skills.manager.searchPlaceholder')}
              className="pl-9"
            />
          </div>
        </div>
      </section>

      <RefreshableContent
        refreshing={refreshing && skills.length > 0}
        className="min-h-0 flex-1"
        contentClassName="h-full"
      >
      <section ref={scrollRef} className="h-full overflow-y-auto px-6 pb-6">
        {loading && skills.length === 0 ? (
          <p className="py-10 text-center text-sm text-muted-foreground">{t('skills.manager.loading')}</p>
        ) : skills.length === 0 ? (
          <div className={`py-14 text-center text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            {tab === 'all' ? t('skills.manager.emptyAll') : t('skills.manager.emptyCategory')}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {skills.map((skill, index) => {
              const Icon = resolveSkillIcon(skill.name)
              return (
                <div
                  key={skill.skill_id}
                  className={`flex flex-col rounded-lg border bg-card p-4${motionEnabled ? ' motion-list-item' : ''}`}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <div className="flex items-start gap-3">
                    <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${resolveSkillIconTone(skill.name)}`}>
                      <Icon className="h-5 w-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-mono text-sm font-medium" title={skill.name}>{skill.name}</p>
                      <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground" title={skill.description}>
                        {skill.description}
                      </p>
                    </div>
                    {canWrite && (
                      <button
                        type="button"
                        onClick={() => void toggleFavorite(skill)}
                        disabled={busyId === skill.skill_id}
                        title={skill.state.favorite ? t('skills.manager.favorite.remove') : t('skills.manager.favorite.add')}
                        className="shrink-0 cursor-pointer rounded-md p-1.5 text-muted-foreground hover:bg-accent"
                      >
                        <Star className={`h-4 w-4 ${skill.state.favorite ? 'fill-warning-400 text-warning-500' : ''}`} />
                      </button>
                    )}
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="rounded bg-muted px-1.5 py-0.5 text-muted-foreground">
                      {scopeLabels[skill.scope] || skill.scope}
                    </span>
                    <span className="rounded bg-muted px-1.5 py-0.5 text-muted-foreground">
                      {sourceLabels[skill.source_type] || skill.source_type}
                    </span>
                    {skill.category && (
                      <span className="rounded bg-muted px-1.5 py-0.5 text-muted-foreground">{skill.category}</span>
                    )}
                    {!skill.enabled && (
                      <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-destructive">{t('skills.manager.disabled')}</span>
                    )}
                    {skill.review_status === 'pending' && (
                      <span className="rounded bg-warning-500/10 px-1.5 py-0.5 text-warning-700">{reviewStatusLabels.pending}</span>
                    )}
                    {skill.review_status === 'rejected' && (
                      <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-destructive">{reviewStatusLabels.rejected}</span>
                    )}
                    <span className="text-muted-foreground">v{skill.current_version_no}</span>
                  </div>

                  <p className="mt-2 text-xs text-muted-foreground">{statsLabel(skill)}</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {skill.updated_at ? t('skills.manager.updatedAt', { time: new Date(skill.updated_at).toLocaleString('zh-CN') }) : ''}
                  </p>

                  <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-3">
                    <Button size="sm" variant="outline" className="h-7 px-2" onClick={() => void openDetail(skill)}>
                      {t('skills.manager.action.detail')}
                    </Button>
                    {canWrite && (
                      <>
                        <Button
                          size="sm"
                          variant={skill.state.installed ? 'secondary' : 'default'}
                          className="h-7 px-2"
                          disabled={busyId === skill.skill_id}
                          onClick={() => void toggleInstall(skill)}
                        >
                          {skill.state.installed ? t('skills.manager.action.uninstall') : <><Download className="mr-1 h-3.5 w-3.5" />{t('skills.manager.action.install')}</>}
                        </Button>
                        {canManage(skill) && (
                          <>
                            <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => void openEdit(skill)}>
                              <Pencil className="mr-1 h-3.5 w-3.5" />{t('skills.manager.action.edit')}
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-7 px-2 text-destructive hover:text-destructive"
                              onClick={() => setPendingDelete(skill)}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </Button>
                          </>
                        )}
                      </>
                    )}
                  </div>
                </div>
              )
            })}
            </div>
            {/* 滑动懒加载哨兵: 进入滚动容器可视区时请求下一页 */}
            <div ref={sentinelRef} className="h-10" />
            {loadingMore && (
              <p className="pb-4 text-center text-sm text-muted-foreground">{t('skills.manager.loadMore')}</p>
            )}
            {!hasMore && !loadingMore && total > 0 && (
              <p className="pb-4 text-center text-xs text-muted-foreground">{t('skills.manager.loadedAll', { count: total })}</p>
            )}
          </>
        )}
      </section>
      </RefreshableContent>

      {/* 详情/版本 */}
      <Dialog open={detail !== null} onOpenChange={(open) => !open && setDetail(null)}>
        <DialogContent className="flex max-h-[88vh] max-w-[760px] flex-col">
          <DialogHeader>
            <DialogTitle className="font-mono">{detail?.skill.name}</DialogTitle>
          </DialogHeader>
          {detailLoading ? (
            <p className="py-8 text-center text-sm text-muted-foreground">{t('skills.manager.loading')}</p>
          ) : detail ? (
            <div className="min-h-0 flex-1 space-y-4 overflow-y-auto pr-1">
              <p className="text-sm text-muted-foreground">{detail.skill.description}</p>
              <div className="flex flex-wrap gap-1.5 text-xs">
                <span className="rounded bg-muted px-1.5 py-0.5">{scopeLabels[detail.skill.scope] || detail.skill.scope}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">{sourceLabels[detail.skill.source_type] || detail.skill.source_type}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">v{detail.skill.current_version_no}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">{statsLabel(detail.skill)}</span>
              </div>
              <div className="space-y-1.5 rounded-md border p-3 text-xs">
                <p>
                  <span className="text-muted-foreground">{t('skills.manager.detail.publicReview')}</span>
                  {reviewStatusLabels[detail.skill.review_status] || detail.skill.review_status || t('skills.manager.reviewStatus.draft')}
                </p>
                {detail.skill.review_status === 'rejected' && detail.skill.review_reason && (
                  <p className="text-destructive">{t('skills.manager.detail.rejectReason', { reason: detail.skill.review_reason })}</p>
                )}
                <p className="text-muted-foreground">
                  {detail.skill.review_status === 'pending'
                    ? t('skills.manager.detail.hint.pending')
                    : detail.skill.review_status === 'approved'
                      ? t('skills.manager.detail.hint.approved')
                      : detail.skill.review_status === 'rejected'
                        ? t('skills.manager.detail.hint.rejected')
                        : t('skills.manager.detail.hint.draft')}
                </p>
                {canWrite && canManage(detail.skill) && detail.skill.review_status !== 'pending' && (
                  <Button
                    size="sm"
                    className="h-7 px-2"
                    onClick={() => setPendingReview(detail.skill)}
                  >
                    {t('skills.manager.detail.reviewSubmit')}
                  </Button>
                )}
              </div>
              <div>
                <p className="mb-1 text-sm font-medium">{t('skills.manager.detail.currentContent')}</p>
                <div className="max-h-72 overflow-y-auto rounded-md bg-muted p-3">
                  {detail.skill.content ? (
                    <MarkdownContent content={detail.skill.content} />
                  ) : (
                    <p className="text-xs text-muted-foreground">{t('skills.manager.detail.noContent')}</p>
                  )}
                </div>
              </div>
              {detail.assets.length > 0 && (
                <div>
                  <p className="mb-1 text-sm font-medium">{t('skills.manager.detail.assets')}</p>
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {detail.assets.map((a) => (
                      <li key={a.relative_path} className="font-mono">
                        {a.relative_path} · {a.size_bytes} B
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <div>
                <p className="mb-1 text-sm font-medium">{t('skills.manager.detail.versionHistory')}</p>
                <ul className="space-y-2">
                  {detail.versions.map((v) => (
                    <li key={v.version_id} className="rounded-md border p-2 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">v{v.version_no}</span>
                        <span className="text-muted-foreground">
                          {v.created_at ? new Date(v.created_at).toLocaleString('zh-CN') : ''}
                        </span>
                      </div>
                      <p className="mt-0.5 text-muted-foreground">{v.change_note || '—'}</p>
                      <div className="mt-1 flex gap-2">
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-6 px-2 text-xs"
                          onClick={() => void loadVersionContent(detail.skill.skill_id, v.version_id)}
                        >
                          {t('skills.manager.detail.viewContent')}
                        </Button>
                        {canWrite && canManage(detail.skill) && v.version_no !== detail.skill.current_version_no && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-6 px-2 text-xs"
                            onClick={() => void handleRollback(v.version_id)}
                          >
                            {t('skills.manager.detail.rollbackTo')}
                          </Button>
                        )}
                      </div>
                      {detailVersionContent[v.version_id] && (
                        <pre className="mt-2 max-h-56 overflow-y-auto whitespace-pre-wrap break-words rounded bg-muted p-2 text-xs">
                          {detailVersionContent[v.version_id]}
                        </pre>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDetail(null)}>{t('skills.manager.detail.close')}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 创建/编辑 */}
      <Dialog open={form !== null} onOpenChange={(open) => !open && setForm(null)}>
        <DialogContent className="flex max-h-[88vh] max-w-[720px] flex-col">
          <DialogHeader>
            <DialogTitle>{form?.mode === 'edit' ? t('skills.manager.form.titleEdit') : t('skills.manager.action.newSkill')}</DialogTitle>
          </DialogHeader>
          {form && (
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
              <Input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder={t('skills.manager.form.namePlaceholder')}
                maxLength={64}
                disabled={form.mode === 'edit'}
              />
              <Input
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                placeholder={t('skills.manager.form.descriptionPlaceholder')}
                maxLength={60}
              />
              <div className="flex gap-2">
                <Input
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                  placeholder={t('skills.manager.form.categoryPlaceholder')}
                />
                <Input
                  value={form.tags}
                  onChange={(e) => setForm({ ...form, tags: e.target.value })}
                  placeholder={t('skills.manager.form.tagsPlaceholder')}
                />
              </div>
              <Textarea
                value={form.content}
                onChange={(e) => setForm({ ...form, content: e.target.value })}
                placeholder={t('skills.manager.form.contentPlaceholder')}
                rows={12}
                className="font-mono text-xs"
              />
              {form.mode === 'create' && (
                <p className="text-xs text-muted-foreground">
                  {t('skills.manager.form.quotaHint')}
                </p>
              )}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setForm(null)}>{t('common.cancel')}</Button>
            <Button onClick={() => void submitForm()} disabled={saving}>
              {saving ? t('skills.manager.form.saving') : form?.mode === 'edit' ? t('skills.manager.form.saveNewVersion') : t('skills.manager.form.saveSkill')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 上传技能包 */}
      <Dialog open={uploadOpen} onOpenChange={(open) => { setUploadOpen(open); if (!open) { setUploadFiles([]); setParsed(null) } }}>
        <DialogContent className="flex max-h-[88vh] max-w-[760px] flex-col">
          <DialogHeader>
            <DialogTitle>{t('skills.manager.action.uploadPackage')}</DialogTitle>
          </DialogHeader>
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
            <input
              ref={uploadInputRef}
              type="file"
              accept=".zip"
              className="hidden"
              onChange={(e) => {
                const files = Array.from(e.target.files || [])
                e.target.value = ''
                void handlePickFiles(files)
              }}
            />
            <input
              ref={uploadDirRef}
              type="file"
              multiple
              className="hidden"
              onChange={(e) => {
                const files = Array.from(e.target.files || [])
                e.target.value = ''
                void handlePickFiles(files)
              }}
              {...({ webkitdirectory: '', directory: '' } as React.InputHTMLAttributes<HTMLInputElement>)}
            />
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => uploadInputRef.current?.click()}>
                <PackagePlus className="mr-1 h-4 w-4" /> {t('skills.manager.upload.pickZip')}
              </Button>
              <Button size="sm" variant="outline" onClick={() => uploadDirRef.current?.click()}>
                <Upload className="mr-1 h-4 w-4" /> {t('skills.manager.upload.pickDirectory')}
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              {t('skills.manager.upload.hint')}
            </p>

            {parsing && <p className="text-sm text-muted-foreground">{t('skills.manager.upload.parsing')}</p>}
            {parsed && (
              <div className="space-y-2 rounded-md border p-3 text-sm">
                <p>
                  <span className="text-muted-foreground">{t('skills.manager.upload.name')}</span>
                  <span className="font-mono">{parsed.name || '—'}</span>
                </p>
                <p><span className="text-muted-foreground">{t('skills.manager.upload.description')}</span>{parsed.description || '—'}</p>
                <p className="text-xs text-muted-foreground">{t('skills.manager.upload.assetCount', { count: parsed.assets.length })}</p>
                {parsed.assets.length > 0 && (
                  <ul className="max-h-40 space-y-0.5 overflow-y-auto text-xs text-muted-foreground">
                    {parsed.assets.map((a) => (
                      <li key={a.relative_path} className="font-mono">{a.relative_path}</li>
                    ))}
                  </ul>
                )}
                {parsed.errors.length > 0 && (
                  <div className="rounded bg-destructive/10 p-2 text-xs text-destructive">
                    {parsed.errors.map((e) => <p key={e}>{e}</p>)}
                  </div>
                )}
                {parsed.warnings.length > 0 && (
                  <div className="rounded bg-warning-500/10 p-2 text-xs text-warning-700">
                    {parsed.warnings.map((w) => <p key={w}>{w}</p>)}
                  </div>
                )}
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setUploadOpen(false)}>{t('common.cancel')}</Button>
            <Button onClick={() => void handleSavePackage()} disabled={!parsed?.valid || uploadSaving || parsing}>
              {uploadSaving ? t('skills.manager.form.saving') : t('skills.manager.upload.confirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        title={t('skills.manager.delete.title')}
        description={t('skills.manager.delete.description', { name: pendingDelete?.name ?? '' })}
        confirmText={t('common.confirmDelete')}
        cancelText={t('common.cancel')}
        loading={deleting}
        onConfirm={handleDelete}
      />

      <ConfirmDialog
        open={pendingReview !== null}
        onOpenChange={(open) => !open && setPendingReview(null)}
        title={t('skills.manager.detail.reviewSubmit')}
        description={t('skills.manager.review.description', { name: pendingReview?.name ?? '' })}
        confirmText={t('skills.manager.review.confirm')}
        cancelText={t('common.cancel')}
        destructive={false}
        loading={reviewSubmitting}
        onConfirm={() => void handleSubmitReview()}
      />
    </div>
  )
}
