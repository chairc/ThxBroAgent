'use client'

import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { ArrowRightLeft, Bot, RefreshCw } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { botApi, adminApi } from '@/lib/api'
import { TransferOwnershipDialog } from './transfer-ownership-dialog'
import type {
  AdminBot,
  AdminBotAclGrant,
  AdminBotVersion,
} from '@/lib/api'
import {
  EMPTY_APPROVAL_FORM,
  EMPTY_BUDGET_FORM,
  EMPTY_RUNTIME_DEFAULTS,
  approvalFormFromConfig,
  budgetFormFromConfig,
  buildApprovalConfig,
  buildBudgetConfig,
  diffRuntimeConfig,
  displayWithInheritance,
  validateApprovalForm,
  validateBudgetForm,
} from '@/lib/bot-config-form'
import type {
  ApprovalEffect,
  ApprovalForm,
  BudgetForm,
  OverrideChange,
  RuntimeDefaults,
} from '@/lib/bot-config-form'

const STATUS_META: Record<AdminBot['status'], { label: string; tone: string }> = {
  draft: { label: '草稿', tone: 'bg-muted text-muted-foreground' },
  active: { label: '已启用', tone: 'bg-emerald-500/10 text-emerald-600' },
  disabled: { label: '已停用', tone: 'bg-amber-500/10 text-amber-600' },
  archived: { label: '已归档', tone: 'bg-red-500/10 text-red-600' },
}

const VISIBILITY_META: Record<AdminBot['visibility'], string> = {
  private: '私有',
  team: '按角色共享',
  public: '公开',
}

const PERMISSION_META: Record<AdminBotAclGrant['permission'], string> = {
  view: '可见',
  use: '运行',
  manage: '管理',
}

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) return error.message
  return fallback
}

/** 统一错误态：错误文案 + 重试按钮（不显示为空列表） */
function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col items-center gap-2 py-6 text-sm text-destructive">
      <p className="text-center">{message}</p>
      <Button variant="outline" size="sm" className="cursor-pointer" onClick={onRetry}>
        重试
      </Button>
    </div>
  )
}

function StatusBadge({ bot }: { bot: AdminBot }) {
  const meta = STATUS_META[bot.status]
  return (
    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${meta.tone}`}>
      {meta.label}
    </span>
  )
}

/**
 * Bot 管理视图（U3）
 *
 * 列表 / 详情 / 版本管理 / ACL 授权四个区域，每个区域都有独立的
 * 加载-错误-空态三态：后端 500/断网时展示错误与重试，不渲染成空列表。
 *
 * 语义约定（与后端一致）：
 * - 已发布版本不可修改，只能新建版本后发布；
 * - ACL 的 manage 不包含 use：有管理权不等于能运行会话。
 */
export function BotManagement({ canTransfer = false }: { canTransfer?: boolean }) {
  const [bots, setBots] = useState<AdminBot[]>([])
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState<string | null>(null)

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<AdminBot | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  /** 转移弹窗开关(仅超管入口) */
  const [transferOpen, setTransferOpen] = useState(false)

  const [versions, setVersions] = useState<AdminBotVersion[]>([])
  const [versionsLoading, setVersionsLoading] = useState(false)
  const [versionsError, setVersionsError] = useState<string | null>(null)

  const [grants, setGrants] = useState<AdminBotAclGrant[]>([])
  const [aclLoading, setAclLoading] = useState(false)
  const [aclError, setAclError] = useState<string | null>(null)

  const [createForm, setCreateForm] = useState({
    slug: '',
    name: '',
    description: '',
    visibility: 'private',
    system_prompt: '',
  })
  const [creating, setCreating] = useState(false)

  const [versionDraft, setVersionDraft] = useState<{
    versionId: string
    systemPrompt: string
    modelName: string
  } | null>(null)
  const [savingVersion, setSavingVersion] = useState(false)

  // U8: 预算/审批表单 + 全局默认（未覆盖键的继承回显数据源）
  const [runtimeDefaults, setRuntimeDefaults] = useState<RuntimeDefaults | null>(null)
  const [budgetForm, setBudgetForm] = useState<BudgetForm>(EMPTY_BUDGET_FORM)
  const [approvalForm, setApprovalForm] = useState<ApprovalForm>(EMPTY_APPROVAL_FORM)
  const [formErrors, setFormErrors] = useState<string[]>([])

  const [grantForm, setGrantForm] = useState<AdminBotAclGrant>({
    subject_type: 'user',
    subject_id: '',
    permission: 'use',
  })
  const [granting, setGranting] = useState(false)

  const loadBots = useCallback(async () => {
    try {
      setListLoading(true)
      setListError(null)
      const data = await botApi.listBots({ scope: 'all', include_archived: true })
      setBots(data.bots || [])
    } catch (error) {
      const message = errorMessage(error, '加载 Bot 列表失败')
      setListError(message)
      toast.error(message)
    } finally {
      setListLoading(false)
    }
  }, [])

  const loadDetail = useCallback(async (botId: string): Promise<AdminBot | null> => {
    try {
      setDetailLoading(true)
      setDetailError(null)
      const data = await botApi.getBot(botId)
      setDetail(data)
      return data
    } catch (error) {
      const message = errorMessage(error, '加载 Bot 详情失败')
      setDetailError(message)
      return null
    } finally {
      setDetailLoading(false)
    }
  }, [])

  const loadVersions = useCallback(async (botId: string) => {
    try {
      setVersionsLoading(true)
      setVersionsError(null)
      const data = await botApi.listVersions(botId)
      setVersions(data.versions || [])
    } catch (error) {
      const message = errorMessage(error, '加载版本列表失败')
      setVersionsError(message)
      toast.error(message)
    } finally {
      setVersionsLoading(false)
    }
  }, [])

  const loadAcl = useCallback(async (botId: string) => {
    try {
      setAclLoading(true)
      setAclError(null)
      const data = await botApi.listAcl(botId)
      setGrants(data.grants || [])
    } catch (error) {
      const message = errorMessage(error, '加载授权列表失败')
      setAclError(message)
      toast.error(message)
    } finally {
      setAclLoading(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 首次挂载拉取 Bot 列表
    loadBots()
  }, [loadBots])

  useEffect(() => {
    // 全局默认只影响“继承自全局”的回显；拉取失败不阻塞编辑，降级为空默认
    let alive = true
    botApi.getRuntimeDefaults()
      .then((data) => {
        if (alive) setRuntimeDefaults(data)
      })
      .catch(() => {
        if (alive) setRuntimeDefaults(EMPTY_RUNTIME_DEFAULTS)
      })
    return () => {
      alive = false
    }
  }, [])

  const selectBot = useCallback((botId: string) => {
    setSelectedId(botId)
    setVersionDraft(null)
    setDetail(null)
    setGrants([])
    setAclError(null)
    void loadVersions(botId)
    // ACL 仅对配置管理者加载；管理员看他人 Bot 时后端会拒绝读取
    void (async () => {
      const data = await loadDetail(botId)
      if (data?.can_manage) await loadAcl(botId)
    })()
  }, [loadDetail, loadVersions, loadAcl])

  const refreshDetail = useCallback(async () => {
    if (!selectedId) return
    const data = await loadDetail(selectedId)
    await loadVersions(selectedId)
    if (data?.can_manage) await loadAcl(selectedId)
  }, [selectedId, loadDetail, loadVersions, loadAcl])

  const handleCreate = useCallback(async () => {
    if (!createForm.slug.trim() || !createForm.name.trim()) {
      toast.error('slug 与名称不能为空')
      return
    }
    try {
      setCreating(true)
      const created = await botApi.createBot({
        slug: createForm.slug.trim(),
        name: createForm.name.trim(),
        description: createForm.description,
        visibility: createForm.visibility,
        config: { system_prompt: createForm.system_prompt },
      })
      toast.success('创建 Bot 成功（已生成 v1 草稿版本）')
      setCreateForm({
        slug: '',
        name: '',
        description: '',
        visibility: 'private',
        system_prompt: '',
      })
      await loadBots()
      selectBot(created.id)
    } catch (error) {
      toast.error(errorMessage(error, '创建 Bot 失败'))
    } finally {
      setCreating(false)
    }
  }, [createForm, loadBots, selectBot])

  const handleStatus = useCallback(async (status: 'active' | 'disabled' | 'archived') => {
    if (!selectedId) return
    try {
      await botApi.setStatus(selectedId, status)
      const label = status === 'active' ? '已启用' : status === 'archived' ? '已归档' : '已停用'
      toast.success(`Bot ${label}`)
      await loadBots()
      await loadDetail(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, '更新 Bot 状态失败'))
    }
  }, [selectedId, loadBots, loadDetail])

  /** 转移 Bot 属主(仅超管): 配置/版本/ACL/入站凭证不变 */
  const handleTransfer = useCallback(async (toUserId: string) => {
    if (!selectedId) return
    await adminApi.transferBot(selectedId, toUserId)
    await loadBots()
    await loadDetail(selectedId)
  }, [selectedId, loadBots, loadDetail])

  const handleSaveDraft = useCallback(async () => {
    if (!selectedId || !versionDraft) return
    const target = versions.find((item) => item.id === versionDraft.versionId)
    if (!target) return
    // 保存前校验：非法值直接拒绝并给出可读原因，不发请求
    const errors = [...validateBudgetForm(budgetForm), ...validateApprovalForm(approvalForm)]
    if (errors.length > 0) {
      setFormErrors(errors)
      return
    }
    setFormErrors([])
    const budget = buildBudgetConfig(budgetForm)
    const approval = buildApprovalConfig(approvalForm)
    const nextConfig = {
      ...target.config,
      system_prompt: versionDraft.systemPrompt,
      model: {
        ...(target.config.model || {}),
        name: versionDraft.modelName,
      },
    }
    // 空对象表示“全部继承全局”，直接移除键避免伪造覆盖
    if (Object.keys(budget).length > 0) nextConfig.budget = budget
    else delete nextConfig.budget
    if (Object.keys(approval).length > 0) nextConfig.approval = approval
    else delete nextConfig.approval
    try {
      setSavingVersion(true)
      await botApi.updateVersion(selectedId, versionDraft.versionId, nextConfig)
      toast.success('草稿版本已保存')
      setVersionDraft(null)
      await loadVersions(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, '保存草稿版本失败'))
    } finally {
      setSavingVersion(false)
    }
  }, [selectedId, versionDraft, versions, loadVersions, budgetForm, approvalForm])

  const handlePublish = useCallback(async (versionId: string) => {
    if (!selectedId) return
    try {
      await botApi.publishVersion(selectedId, versionId)
      toast.success('版本已发布（内容不可再修改）')
      await refreshDetail()
      await loadBots()
    } catch (error) {
      toast.error(errorMessage(error, '发布版本失败'))
    }
  }, [selectedId, refreshDetail, loadBots])

  const handleSwitchActive = useCallback(async (versionId: string) => {
    if (!selectedId) return
    try {
      await botApi.switchActiveVersion(selectedId, versionId)
      toast.success('已切换 active 版本')
      await refreshDetail()
      await loadBots()
    } catch (error) {
      toast.error(errorMessage(error, '切换 active 版本失败'))
    }
  }, [selectedId, refreshDetail, loadBots])

  const handleGrant = useCallback(async () => {
    if (!selectedId) return
    if (!grantForm.subject_id.trim()) {
      toast.error('授权对象 ID 不能为空')
      return
    }
    try {
      setGranting(true)
      await botApi.grantAcl(selectedId, {
        ...grantForm,
        subject_id: grantForm.subject_id.trim(),
      })
      toast.success('授权成功')
      await loadAcl(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, '授权失败'))
    } finally {
      setGranting(false)
    }
  }, [selectedId, grantForm, loadAcl])

  const handleRevoke = useCallback(async (grant: AdminBotAclGrant) => {
    if (!selectedId) return
    try {
      await botApi.revokeAcl(selectedId, grant)
      toast.success('已撤销授权')
      await loadAcl(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, '撤销授权失败'))
    }
  }, [selectedId, loadAcl])

  // 入口能力完全依据后端返回：管理员对他人 Bot 只能停用/归档
  const canManageSelected = Boolean(detail?.can_manage)
  const canOperateSelected = Boolean(detail?.can_manage || detail?.can_admin_operate)

  const startEditDraft = (version: AdminBotVersion) => {
    setVersionDraft({
      versionId: version.id,
      systemPrompt: version.config.system_prompt || '',
      modelName: version.config.model?.name || '',
    })
    setBudgetForm(budgetFormFromConfig(version.config))
    setApprovalForm(approvalFormFromConfig(version.config))
    setFormErrors([])
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          Bot 管理：创建 / 发布版本 / 启停 / ACL 授权（manage 不包含 use；管理员对他人 Bot 仅可停用/归档）
        </p>
        <Button
          variant="outline"
          size="sm"
          className="cursor-pointer"
          onClick={() => void refreshDetail().then(() => loadBots())}
          disabled={listLoading}
        >
          <RefreshCw className={`size-3.5 ${listLoading ? 'animate-spin motion-reduce:animate-none' : ''}`} />
          刷新
        </Button>
      </div>

      {/* 创建 Bot */}
      <section className="rounded-lg border bg-card p-4 space-y-3">
        <h3 className="text-sm font-medium">创建 Bot</h3>
        <div className="grid gap-3 md:grid-cols-2">
          <label className="text-xs text-muted-foreground space-y-1">
            <span>slug（小写字母/数字/中划线）</span>
            <input
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
              value={createForm.slug}
              onChange={(e) => setCreateForm({ ...createForm, slug: e.target.value })}
              placeholder="analyst"
            />
          </label>
          <label className="text-xs text-muted-foreground space-y-1">
            <span>名称</span>
            <input
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
              value={createForm.name}
              onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
              placeholder="数据分析助手"
            />
          </label>
          <label className="text-xs text-muted-foreground space-y-1 md:col-span-2">
            <span>简介</span>
            <input
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
              value={createForm.description}
              onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
            />
          </label>
          <label className="text-xs text-muted-foreground space-y-1">
            <span>可见性</span>
            <select
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
              value={createForm.visibility}
              onChange={(e) => setCreateForm({ ...createForm, visibility: e.target.value })}
            >
              <option value="private">私有</option>
              <option value="team">按角色共享（需配置 role 授权）</option>
              <option value="public">公开</option>
            </select>
          </label>
          <label className="text-xs text-muted-foreground space-y-1 md:col-span-2">
            <span>v1 人设 / 系统提示词</span>
            <textarea
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground min-h-20"
              value={createForm.system_prompt}
              onChange={(e) => setCreateForm({ ...createForm, system_prompt: e.target.value })}
              placeholder="你是一名严谨的数据分析助手……"
            />
          </label>
        </div>
        <Button className="cursor-pointer" onClick={() => void handleCreate()} disabled={creating}>
          {creating ? '创建中…' : '创建 Bot'}
        </Button>
      </section>

      <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
        {/* Bot 列表 */}
        <section className="rounded-lg border bg-card p-3 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium">Bot 列表</h3>
            <span className="text-xs text-muted-foreground">{bots.length} 个</span>
          </div>
          <RefreshableContent refreshing={listLoading && bots.length > 0}>
            {listLoading && bots.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">加载中…</p>
            ) : listError ? (
              <ErrorState message={listError} onRetry={() => void loadBots()} />
            ) : bots.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">
                暂无 Bot，请在上方创建
              </p>
            ) : (
              <ul className="space-y-1.5 max-h-[560px] overflow-y-auto">
                {bots.map((bot) => (
                  <li key={bot.id}>
                    <button
                      type="button"
                      className={`w-full text-left rounded-md border px-3 py-2 transition-colors cursor-pointer ${
                        selectedId === bot.id ? 'border-primary bg-primary/5' : 'hover:bg-muted/50'
                      }`}
                      onClick={() => selectBot(bot.id)}
                    >
                      <div className="flex items-center gap-2">
                        <Bot className="size-4 text-muted-foreground shrink-0" />
                        <span className="font-medium text-sm truncate">{bot.name}</span>
                        <StatusBadge bot={bot} />
                      </div>
                      <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                        <span>{bot.slug}</span>
                        <span>·</span>
                        <span>{VISIBILITY_META[bot.visibility]}</span>
                        {bot.version_no != null && <span>· v{bot.version_no}</span>}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </RefreshableContent>
        </section>

        {/* 详情 / 版本 / ACL */}
        <section className="space-y-4 min-w-0">
          {!selectedId ? (
            <div className="rounded-lg border bg-card p-8 text-center text-sm text-muted-foreground">
              选择左侧 Bot 查看详情、版本与授权
            </div>
          ) : detailLoading && !detail ? (
            <div className="rounded-lg border bg-card p-8 text-center text-sm text-muted-foreground">
              加载中…
            </div>
          ) : detailError ? (
            <div className="rounded-lg border bg-card p-4">
              <ErrorState message={detailError} onRetry={() => void loadDetail(selectedId)} />
            </div>
          ) : detail ? (
            <>
              {/* 详情 */}
              <div className="rounded-lg border bg-card p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium">{detail.name}</span>
                      <Badge variant="outline" className="text-xs">{detail.slug}</Badge>
                      <StatusBadge bot={detail} />
                      <span className="text-xs text-muted-foreground">
                        {VISIBILITY_META[detail.visibility]}
                      </span>
                    </div>
                    <p className="text-sm text-muted-foreground mt-1">
                      {detail.description || '（无简介）'}
                    </p>
                    <p className="text-xs text-muted-foreground mt-1">
                      active 版本：{detail.active_version_id || '未设置'}
                    </p>
                  </div>
                  <div className="flex gap-2 shrink-0">
                    {canOperateSelected && (
                      <>
                        {canManageSelected && (
                          <Button
                            variant="outline"
                            size="sm"
                            className="cursor-pointer"
                            disabled={detail.status === 'active'}
                            onClick={() => void handleStatus('active')}
                          >
                            启用
                          </Button>
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          className="cursor-pointer"
                          disabled={detail.status === 'disabled' || detail.status === 'archived'}
                          onClick={() => void handleStatus('disabled')}
                        >
                          停用
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          className="cursor-pointer"
                          disabled={detail.status === 'archived'}
                          onClick={() => void handleStatus('archived')}
                        >
                          归档
                        </Button>
                      </>
                    )}
                    {canTransfer && (
                      <Button
                        variant="outline"
                        size="sm"
                        className="cursor-pointer"
                        onClick={() => setTransferOpen(true)}
                      >
                        <ArrowRightLeft className="mr-1 h-3.5 w-3.5" />
                        转移
                      </Button>
                    )}
                  </div>
                </div>
              </div>

              {/* 版本 */}
              <div className="rounded-lg border bg-card p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-medium">版本管理</h3>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      className="cursor-pointer"
                      onClick={() => void loadVersions(selectedId)}
                    >
                      刷新
                    </Button>
                    {canManageSelected && (
                      <Button
                        size="sm"
                        className="cursor-pointer"
                        onClick={() => void (async () => {
                          try {
                            await botApi.createVersion(selectedId, {})
                            toast.success('已创建新草稿版本')
                            await loadVersions(selectedId)
                          } catch (error) {
                            toast.error(errorMessage(error, '创建版本失败'))
                          }
                        })()}
                      >
                        新建草稿版本
                      </Button>
                    )}
                  </div>
                </div>

                {versionsLoading && versions.length === 0 ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">加载中…</p>
                ) : versionsError ? (
                  <ErrorState message={versionsError} onRetry={() => void loadVersions(selectedId)} />
                ) : versions.length === 0 ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">暂无版本</p>
                ) : (
                  <ul className="space-y-2">
                    {versions.map((version) => (
                      <li key={version.id} className="rounded-md border px-3 py-2 space-y-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-medium">v{version.version_no}</span>
                          <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${
                            version.status === 'published'
                              ? 'bg-emerald-500/10 text-emerald-600'
                              : 'bg-muted text-muted-foreground'
                          }`}>
                            {version.status === 'published' ? '已发布' : '草稿'}
                          </span>
                          {version.id === detail.active_version_id && (
                            <span className="text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary font-medium">
                              active
                            </span>
                          )}
                          <span className="text-xs text-muted-foreground truncate">
                            model: {version.config.model?.name || '部署默认'}
                          </span>
                        </div>
                        <p className="text-xs text-muted-foreground line-clamp-2">
                          {version.config.system_prompt || '（未设置系统提示词）'}
                        </p>
                        {canManageSelected && (
                          <div className="flex gap-2">
                            {version.status === 'draft' ? (
                              <>
                                <Button
                                  variant="outline"
                                  size="sm"
                                  className="cursor-pointer"
                                  onClick={() => startEditDraft(version)}
                                >
                                  编辑草稿
                                </Button>
                                <Button
                                  size="sm"
                                  className="cursor-pointer"
                                  onClick={() => void handlePublish(version.id)}
                                >
                                  发布
                                </Button>
                              </>
                            ) : (
                              <Button
                                variant="outline"
                                size="sm"
                                className="cursor-pointer"
                                disabled={version.id === detail.active_version_id}
                                onClick={() => void handleSwitchActive(version.id)}
                              >
                                设为 active
                              </Button>
                            )}
                          </div>
                        )}

                        {canManageSelected && versionDraft?.versionId === version.id && (
                          <div className="space-y-2 rounded bg-muted/40 p-3">
                            <label className="block text-xs text-muted-foreground space-y-1">
                              <span>模型名（留空沿用部署模型）</span>
                              <input
                                className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
                                value={versionDraft.modelName}
                                onChange={(e) => setVersionDraft({
                                  ...versionDraft, modelName: e.target.value,
                                })}
                              />
                            </label>
                            <label className="block text-xs text-muted-foreground space-y-1">
                              <span>系统提示词</span>
                              <textarea
                                className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground min-h-24"
                                value={versionDraft.systemPrompt}
                                onChange={(e) => setVersionDraft({
                                  ...versionDraft, systemPrompt: e.target.value,
                                })}
                              />
                            </label>
                            <PolicyFields
                              defaults={runtimeDefaults || EMPTY_RUNTIME_DEFAULTS}
                              budget={budgetForm}
                              approval={approvalForm}
                              errors={formErrors}
                              changes={diffRuntimeConfig(version.config, {
                                budget: buildBudgetConfig(budgetForm),
                                approval: buildApprovalConfig(approvalForm),
                              })}
                              onBudgetChange={(patch) => setBudgetForm((prev) => ({ ...prev, ...patch }))}
                              onApprovalChange={(patch) => setApprovalForm((prev) => ({ ...prev, ...patch }))}
                            />
                            <div className="flex gap-2">
                              <Button
                                size="sm"
                                className="cursor-pointer"
                                disabled={savingVersion}
                                onClick={() => void handleSaveDraft()}
                              >
                                {savingVersion ? '保存中…' : '保存草稿'}
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                className="cursor-pointer"
                                onClick={() => setVersionDraft(null)}
                              >
                                取消
                              </Button>
                            </div>
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {/* ACL：仅配置管理者可见，管理员查看他人 Bot 时不展示 */}
              {canManageSelected && (
              <div className="rounded-lg border bg-card p-4 space-y-3">
                <h3 className="text-sm font-medium">ACL 授权</h3>
                <div className="grid gap-2 md:grid-cols-4">
                  <select
                    className="rounded-md border bg-background px-3 py-2 text-sm text-foreground"
                    value={grantForm.subject_type}
                    onChange={(e) => setGrantForm({
                      ...grantForm,
                      subject_type: e.target.value as AdminBotAclGrant['subject_type'],
                    })}
                  >
                    <option value="user">用户</option>
                    <option value="role">角色</option>
                  </select>
                  <input
                    className="rounded-md border bg-background px-3 py-2 text-sm text-foreground"
                    placeholder={grantForm.subject_type === 'user' ? '用户 ID' : '角色名'}
                    value={grantForm.subject_id}
                    onChange={(e) => setGrantForm({ ...grantForm, subject_id: e.target.value })}
                  />
                  <select
                    className="rounded-md border bg-background px-3 py-2 text-sm text-foreground"
                    value={grantForm.permission}
                    onChange={(e) => setGrantForm({
                      ...grantForm,
                      permission: e.target.value as AdminBotAclGrant['permission'],
                    })}
                  >
                    <option value="view">可见（view）</option>
                    <option value="use">运行（use）</option>
                    <option value="manage">管理（manage）</option>
                  </select>
                  <Button className="cursor-pointer" disabled={granting} onClick={() => void handleGrant()}>
                    {granting ? '授权中…' : '新增授权'}
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  manage 只包含配置管理，不包含 use（需单独授予运行权限）。
                </p>

                {aclLoading && grants.length === 0 ? (
                  <p className="py-4 text-center text-sm text-muted-foreground">加载中…</p>
                ) : aclError ? (
                  <ErrorState message={aclError} onRetry={() => void loadAcl(selectedId)} />
                ) : grants.length === 0 ? (
                  <p className="py-4 text-center text-sm text-muted-foreground">
                    暂无显式授权（owner 与 ACL manage 可管理配置）
                  </p>
                ) : (
                  <ul className="space-y-1.5">
                    {grants.map((grant) => (
                      <li
                        key={`${grant.subject_type}:${grant.subject_id}:${grant.permission}`}
                        className="flex items-center justify-between gap-2 rounded-md border px-3 py-2"
                      >
                        <span className="text-sm truncate">
                          {grant.subject_type === 'user' ? '用户' : '角色'}
                          <code className="mx-1 text-xs bg-muted px-1 py-0.5 rounded">
                            {grant.subject_id}
                          </code>
                          · {PERMISSION_META[grant.permission]}
                        </span>
                        <Button
                          variant="outline"
                          size="sm"
                          className="cursor-pointer"
                          onClick={() => void handleRevoke(grant)}
                        >
                          撤销
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              )}
            </>
          ) : null}
        </section>
      </div>

      <TransferOwnershipDialog
        open={transferOpen}
        onOpenChange={setTransferOpen}
        assetLabel={`Bot「${detail?.name || detail?.slug || ''}」`}
        onTransfer={handleTransfer}
      />
    </div>
  )
}

const INPUT_CLASS =
  'w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground'

/**
 * 预算与审批策略表单（U8）
 *
 * 空输入 = 不覆盖：占位与提示直接展示继承来的全局值并标注“继承自全局”，
 * 避免空白让人误以为没配置。所有改动在保存前经变更预览列出键级差异。
 */
function PolicyFields({
  defaults,
  budget,
  approval,
  errors,
  changes,
  onBudgetChange,
  onApprovalChange,
}: {
  defaults: RuntimeDefaults
  budget: BudgetForm
  approval: ApprovalForm
  errors: string[]
  changes: OverrideChange[]
  onBudgetChange: (patch: Partial<BudgetForm>) => void
  onApprovalChange: (patch: Partial<ApprovalForm>) => void
}) {
  const softPercent = Math.round(defaults.budget.soft_ratio * 100)
  return (
    <div className="space-y-3 rounded-md border border-dashed p-3">
      <h4 className="text-xs font-medium text-foreground">
        预算与审批策略
        <span className="ml-1 font-normal text-muted-foreground">
          （留空表示继承全局默认）
        </span>
      </h4>

      <div className="grid gap-2 md:grid-cols-2">
        <PolicyInput
          label="单次 token 上限"
          ariaLabel="单次token上限"
          value={budget.perTurnTokens}
          inherited={defaults.budget.per_turn.tokens}
          onChange={(value) => onBudgetChange({ perTurnTokens: value })}
        />
        <PolicyInput
          label="单次成本上限（元）"
          ariaLabel="单次成本上限"
          value={budget.perTurnCost}
          inherited={defaults.budget.per_turn.cost}
          onChange={(value) => onBudgetChange({ perTurnCost: value })}
        />
        <PolicyInput
          label="会话 token 上限"
          ariaLabel="会话token上限"
          value={budget.sessionTokens}
          inherited={defaults.budget.session.tokens}
          onChange={(value) => onBudgetChange({ sessionTokens: value })}
        />
        <PolicyInput
          label="会话成本上限（元）"
          ariaLabel="会话成本上限"
          value={budget.sessionCost}
          inherited={defaults.budget.session.cost}
          onChange={(value) => onBudgetChange({ sessionCost: value })}
        />
        <PolicyInput
          label="输入单价（元 / 1K token）"
          ariaLabel="输入单价"
          value={budget.inputPrice}
          inherited={defaults.budget.input_price_per_1k}
          onChange={(value) => onBudgetChange({ inputPrice: value })}
        />
        <PolicyInput
          label="输出单价（元 / 1K token）"
          ariaLabel="输出单价"
          value={budget.outputPrice}
          inherited={defaults.budget.output_price_per_1k}
          onChange={(value) => onBudgetChange({ outputPrice: value })}
        />
        <label className="block text-xs text-muted-foreground space-y-1">
          <span>预算执行模式</span>
          <select
            aria-label="预算执行模式"
            className={INPUT_CLASS}
            value={budget.mode}
            onChange={(e) => onBudgetChange({ mode: e.target.value as BudgetForm['mode'] })}
          >
            <option value="inherit">继承全局</option>
            <option value="observe">observe（只告警不中断）</option>
            <option value="enforce">enforce（达到上限中断）</option>
          </select>
          <span>当前生效：{displayWithInheritance(
            budget.mode === 'inherit' ? '' : budget.mode,
            defaults.budget.mode,
          )}</span>
        </label>
        <PolicyInput
          label="预算灰度比例（0-100）"
          ariaLabel="预算灰度比例"
          value={budget.canaryPercent}
          inherited={defaults.budget.canary_percent}
          onChange={(value) => onBudgetChange({ canaryPercent: value })}
        />
      </div>
      <p className="text-[11px] text-muted-foreground">
        预算总开关：{defaults.budget.enabled ? '已开启' : '未开启'}；会话软阈值（全局 {softPercent}%）
        只告警，单次硬上限达到后任务停止并向用户说明已消耗/上限/调整方式。
      </p>

      <div className="space-y-2 rounded-md bg-muted/30 p-2">
        <div className="grid gap-2 md:grid-cols-2">
          <label className="block text-xs text-muted-foreground space-y-1">
            <span>审批模式（Bot 覆盖）</span>
            <select
              aria-label="审批模式"
              className={INPUT_CLASS}
              value={approval.mode}
              onChange={(e) => onApprovalChange({ mode: e.target.value as ApprovalForm['mode'] })}
            >
              <option value="inherit">继承全局</option>
              <option value="ask">ask（强制审批）</option>
              <option value="deny">deny（直接拦截）</option>
              <option value="allow">allow（回落全局门禁）</option>
            </select>
            <span>当前生效：{displayWithInheritance(
              approval.mode === 'inherit' ? '' : approval.mode,
              defaults.approval.mode,
            )}</span>
          </label>
          <PolicyInput
            label="审批灰度比例（0-100）"
            ariaLabel="审批灰度比例"
            value={approval.canaryPercent}
            inherited={defaults.approval.canary_percent}
            onChange={(value) => onApprovalChange({ canaryPercent: value })}
          />
        </div>
        <p className="text-[11px] text-muted-foreground">
          叠加顺序：Bot deny（不执行）→ Bot ask（强制拦截）→ allow / 未命中回落全局门禁
          （dangerous 白名单：{defaults.approval.enforce_tools.join(', ') || '未配置'}）。
        </p>
        <div className="space-y-2">
          {approval.rules.map((rule, index) => (
            <div key={index} className="flex flex-wrap items-center gap-2">
              <input
                aria-label={`审批规则匹配模式-${index}`}
                className={`${INPUT_CLASS} flex-1 min-w-40`}
                placeholder="工具匹配模式，如 shell_execute 或 write_*"
                value={rule.match}
                onChange={(e) => {
                  const rules = [...approval.rules]
                  rules[index] = { ...rules[index], match: e.target.value }
                  onApprovalChange({ rules })
                }}
              />
              <select
                aria-label={`审批规则效果-${index}`}
                className={INPUT_CLASS}
                value={rule.effect}
                onChange={(e) => {
                  const rules = [...approval.rules]
                  rules[index] = { ...rules[index], effect: e.target.value as ApprovalEffect }
                  onApprovalChange({ rules })
                }}
              >
                <option value="allow">allow</option>
                <option value="ask">ask</option>
                <option value="deny">deny</option>
              </select>
              <Button
                variant="outline"
                size="sm"
                className="cursor-pointer"
                aria-label={`删除审批规则-${index}`}
                onClick={() => onApprovalChange({
                  rules: approval.rules.filter((_, i) => i !== index),
                })}
              >
                删除
              </Button>
            </div>
          ))}
          <Button
            variant="outline"
            size="sm"
            className="cursor-pointer"
            onClick={() => onApprovalChange({
              rules: [...approval.rules, { match: '', effect: 'ask' }],
            })}
          >
            新增审批规则
          </Button>
        </div>
      </div>

      {errors.length > 0 && (
        <ul role="alert" aria-label="配置校验错误" className="space-y-1 text-xs text-destructive">
          {errors.map((message) => (
            <li key={message}>· {message}</li>
          ))}
        </ul>
      )}

      <div aria-label="变更预览" className="space-y-1 text-xs text-muted-foreground">
        <p className="font-medium text-foreground">
          {changes.length > 0
            ? `本次将修改 ${changes.length} 个配置键`
            : '配置与已保存内容一致'}
        </p>
        {changes.length > 0 && (
          <ul className="space-y-0.5">
            {changes.map((change) => (
              <li key={change.key} className="text-[11px]">
                {`${change.key}：${change.before} → ${change.after}`}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function PolicyInput({
  label,
  ariaLabel,
  value,
  inherited,
  onChange,
}: {
  label: string
  ariaLabel: string
  value: string
  inherited: number
  onChange: (value: string) => void
}) {
  return (
    <label className="block text-xs text-muted-foreground space-y-1">
      <span>{label}</span>
      <input
        aria-label={ariaLabel}
        className={INPUT_CLASS}
        value={value}
        placeholder={`继承全局：${inherited}`}
        onChange={(e) => onChange(e.target.value)}
      />
      <span>{displayWithInheritance(value, inherited)}</span>
    </label>
  )
}
