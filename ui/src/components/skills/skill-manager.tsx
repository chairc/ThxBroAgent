'use client'

import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { toast } from 'sonner'
import {
  Download,
  PackagePlus,
  Pencil,
  Plus,
  RefreshCw,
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
import { Textarea } from '@/components/ui/textarea'
import { resolveSkillIcon, resolveSkillIconTone } from '@/components/skill-icon'
import { MarkdownContent } from '@/components/markdown-content'
import { useAuth } from '@/providers/auth-provider'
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

const TABS: { key: TabKey; label: string }[] = [
  { key: 'all', label: '全部技能' },
  { key: 'created', label: '我创建的' },
  { key: 'installed', label: '已安装' },
  { key: 'favorites', label: '已收藏' },
]

const SOURCE_LABELS: Record<string, string> = {
  builtin: '系统内置',
  user_created: '用户创建',
  conversation_summary: '对话提炼',
  imported: '导入',
}

const SCOPE_LABELS: Record<string, string> = {
  system: '系统',
  personal: '个人',
  public: '公开',
  workspace: '工作区',
}

/** 公开审核状态文案(个人技能默认 draft, 提交后 pending, 通过 approved, 驳回 rejected) */
const REVIEW_STATUS_LABELS: Record<string, string> = {
  draft: '未提交审核',
  pending: '审核中',
  approved: '已通过',
  rejected: '已驳回',
}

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
  const [tab, setTab] = useState<TabKey>('all')
  const { user } = useAuth()
  const [q, setQ] = useState('')
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [page, setPage] = useState(0)
  const [total, setTotal] = useState(0)
  const [refreshKey, setRefreshKey] = useState(0)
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
        toast.error(e instanceof Error ? e.message : '加载技能失败')
      }
    } finally {
      if (generation === generationRef.current) {
        setLoading(false)
        setLoadingMore(false)
      }
    }
  }, [tab, q])

  // 页签/搜索变化: 防抖后从第 1 页重新加载
  useEffect(() => {
    const generation = ++generationRef.current
    const timer = window.setTimeout(() => {
      setSkills([])
      setPage(0)
      setTotal(0)
      void fetchPage(1, true, generation)
    }, 250)
    return () => window.clearTimeout(timer)
  }, [tab, q, refreshKey, fetchPage])

  const hasMore = skills.length < total

  const loadMore = useCallback(() => {
    if (loading || loadingMore || !hasMore) return
    void fetchPage(page + 1, false, generationRef.current)
  }, [fetchPage, hasMore, loading, loadingMore, page])

  // 滑动懒加载: 哨兵进入滚动容器可视区时加载下一页
  useEffect(() => {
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
  }, [hasMore, loadMore, skills.length])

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
      toast.error(e instanceof Error ? e.message : '读取技能详情失败')
    } finally {
      setDetailLoading(false)
    }
  }

  const toggleInstall = async (skill: SkillItem) => {
    setBusyId(skill.skill_id)
    try {
      if (skill.state.installed) {
        await skillCenterApi.uninstall(skill.skill_id)
        toast.success(`已卸载「${skill.name}」`)
      } else {
        await skillCenterApi.install(skill.skill_id)
        toast.success(`已安装「${skill.name}」`)
      }
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '操作失败')
    } finally {
      setBusyId(null)
    }
  }

  const toggleFavorite = async (skill: SkillItem) => {
    setBusyId(skill.skill_id)
    try {
      if (skill.state.favorite) {
        await skillCenterApi.unfavorite(skill.skill_id)
      } else {
        await skillCenterApi.favorite(skill.skill_id)
      }
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '操作失败')
    } finally {
      setBusyId(null)
    }
  }

  const openCreate = () => setForm({ ...EMPTY_FORM })

  const openEdit = async (skill: SkillItem) => {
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
    if (!form) return
    if (!SKILL_NAME_PATTERN.test(form.name.trim())) {
      toast.error('技能名仅限小写字母/数字/连字符，且以字母或数字开头')
      return
    }
    if (!form.description.trim()) {
      toast.error('请填写一句话描述（60字符内）')
      return
    }
    if (!form.content.trim()) {
      toast.error('请填写技能正文（操作指南）')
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
        toast.success('技能已创建')
      } else if (form.skillId) {
        await skillCenterApi.updateSkill(form.skillId, {
          description: form.description.trim(),
          content: form.content.trim(),
          category: form.category.trim(),
          tags,
          change_note: '用户编辑技能',
        })
        toast.success('已保存并生成新版本')
      }
      setForm(null)
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await skillCenterApi.deleteSkill(pendingDelete.skill_id)
      toast.success('技能已归档')
      setPendingDelete(null)
      setDetail(null)
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '删除失败')
    } finally {
      setDeleting(false)
    }
  }

  /** 提交公开审核: 通过后其他人可见; 审核期间仅本人可见, 不要重复提交 */
  const handleSubmitReview = async () => {
    if (!pendingReview) return
    setReviewSubmitting(true)
    try {
      await skillCenterApi.submitReview(pendingReview.skill_id)
      toast.success('已提交审核，管理员通过后其他人可见；审核期间仅你可见')
      setPendingReview(null)
      setDetail(null)
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '提交审核失败')
    } finally {
      setReviewSubmitting(false)
    }
  }

  const handlePickFiles = async (files: File[]) => {
    if (files.length === 0) return
    setUploadFiles(files)
    setParsed(null)
    setParsing(true)
    try {
      const result = await skillCenterApi.parsePackage(files)
      setParsed(result)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '技能包解析失败')
    } finally {
      setParsing(false)
    }
  }

  const handleSavePackage = async () => {
    if (!parsed?.valid) return
    setUploadSaving(true)
    try {
      await skillCenterApi.savePackage(uploadFiles)
      toast.success('技能包已保存（未执行其中脚本）')
      setUploadOpen(false)
      setUploadFiles([])
      setParsed(null)
      setTab('created')
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '保存失败')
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
      toast.error(e instanceof Error ? e.message : '读取版本失败')
    }
  }

  const handleRollback = async (versionId: string) => {
    if (!detail) return
    try {
      await skillCenterApi.rollback(detail.skill.skill_id, versionId)
      toast.success('已回滚并生成新版本')
      await openDetail(detail.skill)
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '回滚失败')
    }
  }

  // D5: 个人技能仅属主可编辑；管理员查看他人技能时不展示修改入口
  const canManage = (skill: SkillItem) =>
    skill.scope !== 'system'
    && skill.scope !== 'public'
    && Boolean(user)
    && skill.owner_user_id === user?.user_id

  const statsLabel = useMemo(() => (skill: SkillItem) => {
    const { installs, favorites, uses } = skill.stats
    return `${installs} 安装 · ${favorites} 收藏 · ${uses} 次使用`
  }, [])

  return (
    <div className="flex h-full flex-col">
      <PageHeader
        title="技能中心"
        description="统一管理可复用任务方法：搜索、安装、收藏、创建与上传技能包；编辑会产生新版本，历史可回滚。"
      />

      <section className="shrink-0 px-6 pt-4 pb-4">
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            {TABS.map((t) => (
              <Button
                key={t.key}
                size="sm"
                variant={tab === t.key ? 'default' : 'outline'}
                onClick={() => setTab(t.key)}
              >
                {t.label}
              </Button>
            ))}
            <div className="ml-auto flex items-center gap-2">
              <Button size="sm" variant="outline" onClick={() => setUploadOpen(true)}>
                <Upload className="mr-1 h-4 w-4" /> 上传技能包
              </Button>
              <Button size="sm" onClick={openCreate}>
                <Plus className="mr-1 h-4 w-4" /> 新建技能
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setRefreshKey((k) => k + 1)} disabled={loading}>
                <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              </Button>
            </div>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="搜索技能名称/描述/分类"
              className="pl-9"
            />
          </div>
        </div>
      </section>

      <section ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto px-6 pb-6">
        {loading && skills.length === 0 ? (
          <p className="py-10 text-center text-sm text-muted-foreground">加载中…</p>
        ) : skills.length === 0 ? (
          <div className={`py-14 text-center text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            {tab === 'all' ? '暂无匹配技能。' : '该分类暂无技能。'}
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
                    <button
                      type="button"
                      onClick={() => void toggleFavorite(skill)}
                      disabled={busyId === skill.skill_id}
                      title={skill.state.favorite ? '取消收藏' : '收藏'}
                      className="shrink-0 cursor-pointer rounded-md p-1.5 text-muted-foreground hover:bg-accent"
                    >
                      <Star className={`h-4 w-4 ${skill.state.favorite ? 'fill-amber-400 text-amber-500' : ''}`} />
                    </button>
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="rounded bg-muted px-1.5 py-0.5 text-muted-foreground">
                      {SCOPE_LABELS[skill.scope] || skill.scope}
                    </span>
                    <span className="rounded bg-muted px-1.5 py-0.5 text-muted-foreground">
                      {SOURCE_LABELS[skill.source_type] || skill.source_type}
                    </span>
                    {skill.category && (
                      <span className="rounded bg-muted px-1.5 py-0.5 text-muted-foreground">{skill.category}</span>
                    )}
                    {!skill.enabled && (
                      <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-destructive">已停用</span>
                    )}
                    {skill.review_status === 'pending' && (
                      <span className="rounded bg-amber-500/10 px-1.5 py-0.5 text-amber-700">审核中</span>
                    )}
                    {skill.review_status === 'rejected' && (
                      <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-destructive">已驳回</span>
                    )}
                    <span className="text-muted-foreground">v{skill.current_version_no}</span>
                  </div>

                  <p className="mt-2 text-xs text-muted-foreground">{statsLabel(skill)}</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {skill.updated_at ? `更新于 ${new Date(skill.updated_at).toLocaleString('zh-CN')}` : ''}
                  </p>

                  <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-3">
                    <Button size="sm" variant="outline" className="h-7 px-2" onClick={() => void openDetail(skill)}>
                      详情
                    </Button>
                    <Button
                      size="sm"
                      variant={skill.state.installed ? 'secondary' : 'default'}
                      className="h-7 px-2"
                      disabled={busyId === skill.skill_id}
                      onClick={() => void toggleInstall(skill)}
                    >
                      {skill.state.installed ? '卸载' : <><Download className="mr-1 h-3.5 w-3.5" />安装</>}
                    </Button>
                    {canManage(skill) && (
                      <>
                        <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => void openEdit(skill)}>
                          <Pencil className="mr-1 h-3.5 w-3.5" />编辑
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
                  </div>
                </div>
              )
            })}
            </div>
            {/* 滑动懒加载哨兵: 进入滚动容器可视区时请求下一页 */}
            <div ref={sentinelRef} className="h-10" />
            {loadingMore && (
              <p className="pb-4 text-center text-sm text-muted-foreground">加载更多…</p>
            )}
            {!hasMore && !loadingMore && total > 0 && (
              <p className="pb-4 text-center text-xs text-muted-foreground">已加载全部 {total} 个技能</p>
            )}
          </>
        )}
      </section>

      {/* 详情/版本 */}
      <Dialog open={detail !== null} onOpenChange={(open) => !open && setDetail(null)}>
        <DialogContent className="flex max-h-[88vh] max-w-[760px] flex-col">
          <DialogHeader>
            <DialogTitle className="font-mono">{detail?.skill.name}</DialogTitle>
          </DialogHeader>
          {detailLoading ? (
            <p className="py-8 text-center text-sm text-muted-foreground">加载中…</p>
          ) : detail ? (
            <div className="min-h-0 flex-1 space-y-4 overflow-y-auto pr-1">
              <p className="text-sm text-muted-foreground">{detail.skill.description}</p>
              <div className="flex flex-wrap gap-1.5 text-xs">
                <span className="rounded bg-muted px-1.5 py-0.5">{SCOPE_LABELS[detail.skill.scope] || detail.skill.scope}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">{SOURCE_LABELS[detail.skill.source_type] || detail.skill.source_type}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">v{detail.skill.current_version_no}</span>
                <span className="rounded bg-muted px-1.5 py-0.5">{statsLabel(detail.skill)}</span>
              </div>
              <div className="space-y-1.5 rounded-md border p-3 text-xs">
                <p>
                  <span className="text-muted-foreground">公开审核：</span>
                  {REVIEW_STATUS_LABELS[detail.skill.review_status] || detail.skill.review_status || '未提交审核'}
                </p>
                {detail.skill.review_status === 'rejected' && detail.skill.review_reason && (
                  <p className="text-destructive">驳回原因：{detail.skill.review_reason}</p>
                )}
                <p className="text-muted-foreground">
                  {detail.skill.review_status === 'pending'
                    ? '已提交，等待管理员审核；通过前仅你可见，请勿重复提交。'
                    : detail.skill.review_status === 'approved'
                      ? '已通过审核，其他用户可见。'
                      : detail.skill.review_status === 'rejected'
                        ? '按驳回原因修改后可重新提交审核。'
                        : '当前仅你可见；提交审核通过后其他用户可见。'}
                </p>
                {canManage(detail.skill) && detail.skill.review_status !== 'pending' && (
                  <Button
                    size="sm"
                    className="h-7 px-2"
                    onClick={() => setPendingReview(detail.skill)}
                  >
                    提交公开审核
                  </Button>
                )}
              </div>
              <div>
                <p className="mb-1 text-sm font-medium">当前正文</p>
                <div className="max-h-72 overflow-y-auto rounded-md bg-muted p-3">
                  {detail.skill.content ? (
                    <MarkdownContent content={detail.skill.content} />
                  ) : (
                    <p className="text-xs text-muted-foreground">（无正文）</p>
                  )}
                </div>
              </div>
              {detail.assets.length > 0 && (
                <div>
                  <p className="mb-1 text-sm font-medium">资源清单</p>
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
                <p className="mb-1 text-sm font-medium">版本历史</p>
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
                          查看内容
                        </Button>
                        {canManage(detail.skill) && v.version_no !== detail.skill.current_version_no && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-6 px-2 text-xs"
                            onClick={() => void handleRollback(v.version_id)}
                          >
                            回滚到此版本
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
            <Button variant="outline" onClick={() => setDetail(null)}>关闭</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 创建/编辑 */}
      <Dialog open={form !== null} onOpenChange={(open) => !open && setForm(null)}>
        <DialogContent className="flex max-h-[88vh] max-w-[720px] flex-col">
          <DialogHeader>
            <DialogTitle>{form?.mode === 'edit' ? '编辑技能（新增版本）' : '新建技能'}</DialogTitle>
          </DialogHeader>
          {form && (
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
              <Input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="技能名（小写字母/数字/连字符）"
                maxLength={64}
                disabled={form.mode === 'edit'}
              />
              <Input
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                placeholder="一句话描述（60字符内）"
                maxLength={60}
              />
              <div className="flex gap-2">
                <Input
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                  placeholder="分类（可选）"
                />
                <Input
                  value={form.tags}
                  onChange={(e) => setForm({ ...form, tags: e.target.value })}
                  placeholder="标签，逗号分隔（可选）"
                />
              </div>
              <Textarea
                value={form.content}
                onChange={(e) => setForm({ ...form, content: e.target.value })}
                placeholder="技能正文（Markdown 操作指南：目标 / 前置条件 / 步骤 / 注意事项）"
                rows={12}
                className="font-mono text-xs"
              />
              {form.mode === 'create' && (
                <p className="text-xs text-muted-foreground">
                  个人技能上限 5 个；达到上限时请先归档不再使用的技能，或联系超级管理员调整配额。
                </p>
              )}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setForm(null)}>取消</Button>
            <Button onClick={() => void submitForm()} disabled={saving}>
              {saving ? '保存中…' : form?.mode === 'edit' ? '保存并生成新版本' : '保存技能'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 上传技能包 */}
      <Dialog open={uploadOpen} onOpenChange={(open) => { setUploadOpen(open); if (!open) { setUploadFiles([]); setParsed(null) } }}>
        <DialogContent className="flex max-h-[88vh] max-w-[760px] flex-col">
          <DialogHeader>
            <DialogTitle>上传技能包</DialogTitle>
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
                <PackagePlus className="mr-1 h-4 w-4" /> 选择 ZIP
              </Button>
              <Button size="sm" variant="outline" onClick={() => uploadDirRef.current?.click()}>
                <Upload className="mr-1 h-4 w-4" /> 选择技能目录
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              技能包需包含 SKILL.md，资源放在 scripts/、references/、assets/、templates/、examples/ 下。
              仅保存与审核，不自动执行脚本。
            </p>

            {parsing && <p className="text-sm text-muted-foreground">解析中…</p>}
            {parsed && (
              <div className="space-y-2 rounded-md border p-3 text-sm">
                <p>
                  <span className="text-muted-foreground">技能名：</span>
                  <span className="font-mono">{parsed.name || '—'}</span>
                </p>
                <p><span className="text-muted-foreground">描述：</span>{parsed.description || '—'}</p>
                <p className="text-xs text-muted-foreground">资源 {parsed.assets.length} 个</p>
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
                  <div className="rounded bg-amber-500/10 p-2 text-xs text-amber-700">
                    {parsed.warnings.map((w) => <p key={w}>{w}</p>)}
                  </div>
                )}
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setUploadOpen(false)}>取消</Button>
            <Button onClick={() => void handleSavePackage()} disabled={!parsed?.valid || uploadSaving || parsing}>
              {uploadSaving ? '保存中…' : '确认保存'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        description={
          <>
            确定删除技能 <span className="font-mono">{pendingDelete?.name}</span> 吗？
            删除为软删除/归档，历史版本与调用统计会保留。
          </>
        }
        loading={deleting}
        onConfirm={handleDelete}
      />

      <ConfirmDialog
        open={pendingReview !== null}
        onOpenChange={(open) => !open && setPendingReview(null)}
        title="提交公开审核"
        description={
          <>
            技能 <span className="font-mono">{pendingReview?.name}</span> 将转为公开技能并进入管理员审核。
            审核通过后其他用户可见；审核期间仅你可见，请勿重复提交。
          </>
        }
        confirmText="提交审核"
        destructive={false}
        loading={reviewSubmitting}
        onConfirm={() => void handleSubmitReview()}
      />
    </div>
  )
}
