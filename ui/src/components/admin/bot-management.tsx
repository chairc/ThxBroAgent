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
import { ArrowRightLeft, Bot } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import type { MessageKey } from '@/i18n/types'
import { botApi, adminApi } from '@/lib/api'
import { playContentEnter } from '@/lib/ui/motion-transition'
import { cn } from '@/lib/utils'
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
} from '@/lib/bots/bot-config-form'
import type {
  ApprovalEffect,
  ApprovalForm,
  BudgetForm,
  OverrideChange,
  RuntimeDefaults,
} from '@/lib/bots/bot-config-form'

const STATUS_META: Record<AdminBot['status'], { labelKey: MessageKey; tone: string }> = {
  draft: { labelKey: 'admin.bots.status.draft', tone: 'bg-muted text-muted-foreground' },
  active: { labelKey: 'admin.bots.status.active', tone: 'bg-success-500/10 text-success-600' },
  disabled: { labelKey: 'admin.bots.status.disabled', tone: 'bg-warning-500/10 text-warning-600' },
  archived: { labelKey: 'admin.bots.status.archived', tone: 'bg-destructive-500/10 text-destructive-600' },
}

const VISIBILITY_META: Record<AdminBot['visibility'], MessageKey> = {
  private: 'admin.bots.visibility.private',
  team: 'admin.bots.visibility.team',
  public: 'admin.bots.visibility.public',
}

const PERMISSION_META: Record<AdminBotAclGrant['permission'], MessageKey> = {
  view: 'admin.bots.permission.view',
  use: 'admin.bots.permission.use',
  manage: 'admin.bots.permission.manage',
}

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) return error.message
  return fallback
}

/** 归属人展示：显示名 > 用户名 > 用户 ID 前 8 位；无归属返回 null */
function ownerLabel(bot: AdminBot): string | null {
  return bot.owner_display_name || bot.owner_username || bot.owner_user_id?.slice(0, 8) || null
}

/** 统一错误态：错误文案 + 重试按钮（不显示为空列表） */
function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  const { t } = useI18n()
  return (
    <div className="flex flex-col items-center gap-2 py-6 text-sm text-destructive">
      <p className="text-center">{message}</p>
      <Button variant="outline" size="sm" className="cursor-pointer" onClick={onRetry}>
        {t('common.retry')}
      </Button>
    </div>
  )
}

function StatusBadge({ bot }: { bot: AdminBot }) {
  const { t } = useI18n()
  const meta = STATUS_META[bot.status]
  return (
    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${meta.tone}`}>
      {t(meta.labelKey)}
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
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.bot.read')
  const canWrite = can('admin.bot.write')
  /** 右侧详情区容器: 切换 Bot 时播放入场过渡 */
  const contentRef = useRef<HTMLElement>(null)
  /** 上一次选中的 Bot: 首次挂载不播放 */
  const previousSelectedIdRef = useRef<string | null>(null)
  const [bots, setBots] = useState<AdminBot[]>([])
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState<string | null>(null)

  const [selectedId, setSelectedId] = useState<string | null>(null)
  // 选中切换动效: 与后台其他子视图共用同一入场过渡
  useEffect(() => {
    if (previousSelectedIdRef.current === selectedId) return
    previousSelectedIdRef.current = selectedId
    if (!selectedId) return
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [selectedId, motionEnabled])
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
    if (!canRead) {
      setListLoading(false)
      return
    }
    try {
      setListLoading(true)
      setListError(null)
      const data = await botApi.listBots({ scope: 'all', include_archived: true })
      setBots(data.bots || [])
    } catch (error) {
      const message = errorMessage(error, t('admin.bots.toast.loadListFailed'))
      setListError(message)
      toast.error(message)
    } finally {
      setListLoading(false)
    }
  }, [canRead, t])

  const loadDetail = useCallback(async (botId: string): Promise<AdminBot | null> => {
    try {
      setDetailLoading(true)
      setDetailError(null)
      const data = await botApi.getBot(botId)
      setDetail(data)
      return data
    } catch (error) {
      const message = errorMessage(error, t('admin.bots.toast.loadDetailFailed'))
      setDetailError(message)
      return null
    } finally {
      setDetailLoading(false)
    }
  }, [t])

  const loadVersions = useCallback(async (botId: string) => {
    try {
      setVersionsLoading(true)
      setVersionsError(null)
      const data = await botApi.listVersions(botId)
      setVersions(data.versions || [])
    } catch (error) {
      const message = errorMessage(error, t('admin.bots.toast.loadVersionsFailed'))
      setVersionsError(message)
      toast.error(message)
    } finally {
      setVersionsLoading(false)
    }
  }, [t])

  const loadAcl = useCallback(async (botId: string) => {
    try {
      setAclLoading(true)
      setAclError(null)
      const data = await botApi.listAcl(botId)
      setGrants(data.grants || [])
    } catch (error) {
      const message = errorMessage(error, t('admin.bots.toast.loadGrantsFailed'))
      setAclError(message)
      toast.error(message)
    } finally {
      setAclLoading(false)
    }
  }, [t])

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 首次挂载拉取 Bot 列表
    loadBots()
  }, [canRead, loadBots])

  useEffect(() => {
    if (!canRead) return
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
  }, [canRead])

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
      if (canWrite && data?.can_manage) await loadAcl(botId)
    })()
  }, [canWrite, loadDetail, loadVersions, loadAcl])

  const refreshDetail = useCallback(async () => {
    if (!selectedId) return
    const data = await loadDetail(selectedId)
    await loadVersions(selectedId)
    if (canWrite && data?.can_manage) await loadAcl(selectedId)
  }, [canWrite, selectedId, loadDetail, loadVersions, loadAcl])

  /** 刷新列表与当前选中详情 */
  const refreshAll = useCallback(async () => {
    if (selectedId) await refreshDetail()
    await loadBots()
  }, [selectedId, refreshDetail, loadBots])

  const { refreshing, refresh } = useRefresh(refreshAll)

  /** 单独刷新当前 Bot 的版本列表 */
  const { refreshing: versionsRefreshing, refresh: refreshVersions } = useRefresh(
    useCallback(
      () => (selectedId ? loadVersions(selectedId) : Promise.resolve()),
      [selectedId, loadVersions],
    ),
  )

  const handleCreate = useCallback(async () => {
    if (!canWrite) return
    if (!createForm.slug.trim() || !createForm.name.trim()) {
      toast.error(t('admin.bots.toast.createMissingFields'))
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
      toast.success(t('admin.bots.toast.created'))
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
      toast.error(errorMessage(error, t('admin.bots.toast.createFailed')))
    } finally {
      setCreating(false)
    }
  }, [createForm, loadBots, selectBot, t])

  const handleStatus = useCallback(async (status: 'active' | 'disabled' | 'archived') => {
    if (!selectedId || !canWrite) return
    try {
      await botApi.setStatus(selectedId, status)
      const labelKey: MessageKey =
        status === 'active'
          ? 'admin.bots.status.active'
          : status === 'archived'
            ? 'admin.bots.status.archived'
            : 'admin.bots.status.disabled'
      toast.success(t('admin.bots.toast.statusChanged', { status: t(labelKey) }))
      await loadBots()
      await loadDetail(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, t('admin.bots.toast.statusFailed')))
    }
  }, [selectedId, loadBots, loadDetail, t])

  /** 转移 Bot 属主(仅超管): 配置/版本/ACL/入站凭证不变 */
  const handleTransfer = useCallback(async (toUserId: string) => {
    if (!selectedId) return
    await adminApi.transferBot(selectedId, toUserId)
    await loadBots()
    await loadDetail(selectedId)
  }, [selectedId, loadBots, loadDetail])

  const handleSaveDraft = useCallback(async () => {
    if (!selectedId || !versionDraft || !canWrite) return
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
      toast.success(t('admin.bots.toast.draftSaved'))
      setVersionDraft(null)
      await loadVersions(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, t('admin.bots.toast.draftSaveFailed')))
    } finally {
      setSavingVersion(false)
    }
  }, [selectedId, versionDraft, versions, loadVersions, budgetForm, approvalForm, t])

  const handlePublish = useCallback(async (versionId: string) => {
    if (!selectedId || !canWrite) return
    try {
      await botApi.publishVersion(selectedId, versionId)
      toast.success(t('admin.bots.toast.published'))
      await refreshDetail()
      await loadBots()
    } catch (error) {
      toast.error(errorMessage(error, t('admin.bots.toast.publishFailed')))
    }
  }, [selectedId, refreshDetail, loadBots, t])

  const handleSwitchActive = useCallback(async (versionId: string) => {
    if (!selectedId || !canWrite) return
    try {
      await botApi.switchActiveVersion(selectedId, versionId)
      toast.success(t('admin.bots.toast.activeSwitched'))
      await refreshDetail()
      await loadBots()
    } catch (error) {
      toast.error(errorMessage(error, t('admin.bots.toast.switchFailed')))
    }
  }, [selectedId, refreshDetail, loadBots, t])

  const handleGrant = useCallback(async () => {
    if (!selectedId || !canWrite) return
    if (!grantForm.subject_id.trim()) {
      toast.error(t('admin.bots.toast.grantSubjectRequired'))
      return
    }
    try {
      setGranting(true)
      await botApi.grantAcl(selectedId, {
        ...grantForm,
        subject_id: grantForm.subject_id.trim(),
      })
      toast.success(t('admin.bots.toast.granted'))
      await loadAcl(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, t('admin.bots.toast.grantFailed')))
    } finally {
      setGranting(false)
    }
  }, [selectedId, grantForm, loadAcl, t])

  const handleRevoke = useCallback(async (grant: AdminBotAclGrant) => {
    if (!selectedId || !canWrite) return
    try {
      await botApi.revokeAcl(selectedId, grant)
      toast.success(t('admin.bots.toast.revoked'))
      await loadAcl(selectedId)
    } catch (error) {
      toast.error(errorMessage(error, t('admin.bots.toast.revokeFailed')))
    }
  }, [selectedId, loadAcl, t])

  // 入口能力完全依据后端返回：管理员对他人 Bot 只能停用/归档
  const canManageSelected = canWrite && Boolean(detail?.can_manage)
  const canOperateSelected = canWrite && Boolean(detail?.can_manage || detail?.can_admin_operate)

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

  if (!canRead) {
    return (
      <div className="space-y-4">
        <div>
          <h3 className="text-base font-medium">{t('admin.system.panel.view.bots')}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {t('admin.bots.header.description')}
          </p>
        </div>
        <p className="py-12 text-center text-sm text-muted-foreground">
          {t('admin.bots.noReadPermission')}
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-base font-medium">{t('admin.system.panel.view.bots')}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {t('admin.bots.header.description')}
          </p>
          {!canWrite && (
            <p className="mt-0.5 text-xs text-muted-foreground">
              {t('admin.bots.readonlyHint')}
            </p>
          )}
        </div>
        <Button
          variant="outline"
          size="sm"
          className="cursor-pointer"
          onClick={() => void refresh()}
          disabled={listLoading || refreshing}
        >
          <RefreshIcon spinning={refreshing} className="size-3.5" />
          {t('admin.bots.action.refresh')}
        </Button>
      </div>

      {/* 创建 Bot */}
      {canWrite && (
      <section className="rounded-lg border bg-card p-4 space-y-3">
        <h3 className="text-sm font-medium">{t('admin.bots.create.title')}</h3>
        <div className="grid gap-3 md:grid-cols-2">
          <label className="text-xs text-muted-foreground space-y-1">
            <span>{t('admin.bots.form.slugLabel')}</span>
            <input
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
              value={createForm.slug}
              onChange={(e) => setCreateForm({ ...createForm, slug: e.target.value })}
              placeholder={t('admin.bots.form.slugPlaceholder')}
            />
          </label>
          <label className="text-xs text-muted-foreground space-y-1">
            <span>{t('admin.bots.form.name')}</span>
            <input
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
              value={createForm.name}
              onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
              placeholder={t('admin.bots.form.namePlaceholder')}
            />
          </label>
          <label className="text-xs text-muted-foreground space-y-1 md:col-span-2">
            <span>{t('admin.bots.form.description')}</span>
            <input
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
              value={createForm.description}
              onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
            />
          </label>
          <label className="text-xs text-muted-foreground space-y-1">
            <span>{t('admin.bots.form.visibility')}</span>
            <Select
              value={createForm.visibility}
              onValueChange={(value) => setCreateForm({ ...createForm, visibility: value })}
            >
              <SelectTrigger className="h-9">
                <SelectValue
                  placeholder={t(
                    createForm.visibility === 'team'
                      ? 'admin.bots.form.visibilityTeamOption'
                      : createForm.visibility === 'public'
                        ? 'admin.bots.visibility.public'
                        : 'admin.bots.visibility.private',
                  )}
                />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="private">{t('admin.bots.visibility.private')}</SelectItem>
                <SelectItem value="team">{t('admin.bots.form.visibilityTeamOption')}</SelectItem>
                <SelectItem value="public">{t('admin.bots.visibility.public')}</SelectItem>
              </SelectContent>
            </Select>
          </label>
          <label className="text-xs text-muted-foreground space-y-1 md:col-span-2">
            <span>{t('admin.bots.form.systemPrompt')}</span>
            <textarea
              className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground min-h-20"
              value={createForm.system_prompt}
              onChange={(e) => setCreateForm({ ...createForm, system_prompt: e.target.value })}
              placeholder={t('admin.bots.form.systemPromptPlaceholder')}
            />
          </label>
        </div>
        <Button className="cursor-pointer" onClick={() => void handleCreate()} disabled={creating}>
          {creating ? t('admin.bots.create.submitting') : t('admin.bots.create.submit')}
        </Button>
      </section>
      )}

      <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
        {/* Bot 列表 */}
        <section className="rounded-lg border bg-card p-3 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium">{t('admin.bots.list.title')}</h3>
            <span className="text-xs text-muted-foreground">
              {t('admin.bots.list.count', { count: bots.length })}
            </span>
          </div>
          <RefreshableContent refreshing={refreshing && bots.length > 0}>
            {listLoading && bots.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">
                {t('admin.bots.loading')}
              </p>
            ) : listError ? (
              <ErrorState message={listError} onRetry={() => void loadBots()} />
            ) : bots.length === 0 ? (
              <p className={cn('py-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
                {t('admin.bots.list.empty')}
              </p>
            ) : (
              <ul className={cn('space-y-1.5 max-h-[560px] overflow-y-auto', motionEnabled && 'motion-fade-up')}>
                {bots.map((bot, index) => (
                  <li
                    key={bot.id}
                    className={cn(motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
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
                        <span>{t(VISIBILITY_META[bot.visibility])}</span>
                        {bot.version_no != null && <span>· v{bot.version_no}</span>}
                      </div>
                      <div className="mt-0.5 text-xs text-muted-foreground">
                        {t('admin.bots.list.owner', {
                          name: ownerLabel(bot) ?? t('admin.bots.list.ownerSystem'),
                        })}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </RefreshableContent>
        </section>

        {/* 详情 / 版本 / ACL */}
        <section ref={contentRef} className="space-y-4 min-w-0">
          {!selectedId ? (
            <div className="rounded-lg border bg-card p-8 text-center text-sm text-muted-foreground">
              {t('admin.bots.detail.selectPrompt')}
            </div>
          ) : detailLoading && !detail ? (
            <div className="rounded-lg border bg-card p-8 text-center text-sm text-muted-foreground">
              {t('admin.bots.loading')}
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
                        {t(VISIBILITY_META[detail.visibility])}
                      </span>
                    </div>
                    <p className="text-sm text-muted-foreground mt-1">
                      {detail.description || t('admin.bots.detail.noDescription')}
                    </p>
                    <p className="text-xs text-muted-foreground mt-1">
                      {t('admin.bots.detail.activeVersion', {
                        value: detail.active_version_id || t('admin.bots.detail.notSet'),
                      })}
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
                            {t('admin.bots.action.enable')}
                          </Button>
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          className="cursor-pointer"
                          disabled={detail.status === 'disabled' || detail.status === 'archived'}
                          onClick={() => void handleStatus('disabled')}
                        >
                          {t('admin.bots.action.disable')}
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          className="cursor-pointer"
                          disabled={detail.status === 'archived'}
                          onClick={() => void handleStatus('archived')}
                        >
                          {t('admin.bots.action.archive')}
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
                        {t('admin.bots.action.transfer')}
                      </Button>
                    )}
                  </div>
                </div>
              </div>

              {/* 版本 */}
              <div className="rounded-lg border bg-card p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-medium">{t('admin.bots.versions.title')}</h3>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      className="cursor-pointer"
                      disabled={versionsRefreshing}
                      onClick={() => void refreshVersions()}
                    >
                      <RefreshIcon spinning={versionsRefreshing} className="mr-1 h-3.5 w-3.5" />
                      {t('admin.bots.action.refresh')}
                    </Button>
                    {canManageSelected && (
                      <Button
                        size="sm"
                        className="cursor-pointer"
                        onClick={() => void (async () => {
                          try {
                            await botApi.createVersion(selectedId, {})
                            toast.success(t('admin.bots.toast.versionCreated'))
                            await loadVersions(selectedId)
                          } catch (error) {
                            toast.error(errorMessage(error, t('admin.bots.toast.versionCreateFailed')))
                          }
                        })()}
                      >
                        {t('admin.bots.versions.createDraft')}
                      </Button>
                    )}
                  </div>
                </div>

                <RefreshableContent refreshing={versionsRefreshing && versions.length > 0}>
                {versionsLoading && versions.length === 0 ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    {t('admin.bots.loading')}
                  </p>
                ) : versionsError ? (
                  <ErrorState message={versionsError} onRetry={() => void loadVersions(selectedId)} />
                ) : versions.length === 0 ? (
                  <p className={cn('py-6 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
                    {t('admin.bots.versions.empty')}
                  </p>
                ) : (
                  <ul className={cn('space-y-2', motionEnabled && 'motion-fade-up')}>
                    {versions.map((version, index) => (
                      <li
                        key={version.id}
                        className={cn('rounded-md border px-3 py-2 space-y-2', motionEnabled && 'motion-list-item')}
                        style={
                          motionEnabled
                            ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                            : undefined
                        }
                      >
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-medium">v{version.version_no}</span>
                          <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${
                            version.status === 'published'
                              ? 'bg-success-500/10 text-success-600'
                              : 'bg-muted text-muted-foreground'
                          }`}>
                            {version.status === 'published'
                              ? t('admin.bots.version.published')
                              : t('admin.bots.status.draft')}
                          </span>
                          {version.id === detail.active_version_id && (
                            <span className="text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary font-medium">
                              {t('admin.bots.version.activeBadge')}
                            </span>
                          )}
                          <span className="text-xs text-muted-foreground truncate">
                            {t('admin.bots.version.model', {
                              name: version.config.model?.name || t('admin.bots.version.defaultModel'),
                            })}
                          </span>
                        </div>
                        <p className="text-xs text-muted-foreground line-clamp-2">
                          {version.config.system_prompt || t('admin.bots.version.noSystemPrompt')}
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
                                  {t('admin.bots.versions.editDraft')}
                                </Button>
                                <Button
                                  size="sm"
                                  className="cursor-pointer"
                                  onClick={() => void handlePublish(version.id)}
                                >
                                  {t('admin.bots.versions.publish')}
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
                                {t('admin.bots.versions.setActive')}
                              </Button>
                            )}
                          </div>
                        )}

                        {canManageSelected && versionDraft?.versionId === version.id && (
                          <div className="space-y-2 rounded bg-muted/40 p-3">
                            <label className="block text-xs text-muted-foreground space-y-1">
                              <span>{t('admin.bots.form.modelName')}</span>
                              <input
                                className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground"
                                value={versionDraft.modelName}
                                onChange={(e) => setVersionDraft({
                                  ...versionDraft, modelName: e.target.value,
                                })}
                              />
                            </label>
                            <label className="block text-xs text-muted-foreground space-y-1">
                              <span>{t('admin.bots.form.systemPromptField')}</span>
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
                                {savingVersion
                                  ? t('admin.bots.versions.savingDraft')
                                  : t('admin.bots.versions.saveDraft')}
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                className="cursor-pointer"
                                onClick={() => setVersionDraft(null)}
                              >
                                {t('common.cancel')}
                              </Button>
                            </div>
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                </RefreshableContent>
              </div>

              {/* ACL：仅配置管理者可见，管理员查看他人 Bot 时不展示 */}
              {canManageSelected && (
              <div className="rounded-lg border bg-card p-4 space-y-3">
                <h3 className="text-sm font-medium">{t('admin.bots.acl.title')}</h3>
                <div className="grid gap-2 md:grid-cols-4">
                  <Select
                    value={grantForm.subject_type}
                    onValueChange={(value) => setGrantForm({
                      ...grantForm,
                      subject_type: value as AdminBotAclGrant['subject_type'],
                    })}
                  >
                    <SelectTrigger className="h-9">
                      <SelectValue
                        placeholder={t(
                          grantForm.subject_type === 'role'
                            ? 'admin.bots.acl.subjectRole'
                            : 'admin.bots.acl.subjectUser',
                        )}
                      />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="user">{t('admin.bots.acl.subjectUser')}</SelectItem>
                      <SelectItem value="role">{t('admin.bots.acl.subjectRole')}</SelectItem>
                    </SelectContent>
                  </Select>
                  <input
                    className="rounded-md border bg-background px-3 py-2 text-sm text-foreground"
                    placeholder={
                      grantForm.subject_type === 'user'
                        ? t('admin.bots.acl.userIdPlaceholder')
                        : t('admin.bots.acl.roleNamePlaceholder')
                    }
                    value={grantForm.subject_id}
                    onChange={(e) => setGrantForm({ ...grantForm, subject_id: e.target.value })}
                  />
                  <Select
                    value={grantForm.permission}
                    onValueChange={(value) => setGrantForm({
                      ...grantForm,
                      permission: value as AdminBotAclGrant['permission'],
                    })}
                  >
                    <SelectTrigger className="h-9">
                      <SelectValue
                        placeholder={t(
                          grantForm.permission === 'manage'
                            ? 'admin.bots.acl.permissionManage'
                            : grantForm.permission === 'use'
                              ? 'admin.bots.acl.permissionUse'
                              : 'admin.bots.acl.permissionView',
                        )}
                      />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="view">{t('admin.bots.acl.permissionView')}</SelectItem>
                      <SelectItem value="use">{t('admin.bots.acl.permissionUse')}</SelectItem>
                      <SelectItem value="manage">{t('admin.bots.acl.permissionManage')}</SelectItem>
                    </SelectContent>
                  </Select>
                  <Button className="cursor-pointer" disabled={granting} onClick={() => void handleGrant()}>
                    {granting ? t('admin.bots.acl.granting') : t('admin.bots.acl.grant')}
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  {t('admin.bots.acl.hint')}
                </p>

                {aclLoading && grants.length === 0 ? (
                  <p className="py-4 text-center text-sm text-muted-foreground">
                    {t('admin.bots.loading')}
                  </p>
                ) : aclError ? (
                  <ErrorState message={aclError} onRetry={() => void loadAcl(selectedId)} />
                ) : grants.length === 0 ? (
                  <p className={cn('py-4 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
                    {t('admin.bots.acl.empty')}
                  </p>
                ) : (
                  <ul className={cn('space-y-1.5', motionEnabled && 'motion-fade-up')}>
                    {grants.map((grant, index) => (
                      <li
                        key={`${grant.subject_type}:${grant.subject_id}:${grant.permission}`}
                        className={cn(
                          'flex items-center justify-between gap-2 rounded-md border px-3 py-2',
                          motionEnabled && 'motion-list-item',
                        )}
                        style={
                          motionEnabled
                            ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                            : undefined
                        }
                      >
                        <span className="text-sm truncate">
                          {grant.subject_type === 'user'
                            ? t('admin.bots.acl.subjectUser')
                            : t('admin.bots.acl.subjectRole')}
                          <code className="mx-1 text-xs bg-muted px-1 py-0.5 rounded">
                            {grant.subject_id}
                          </code>
                          · {t(PERMISSION_META[grant.permission])}
                        </span>
                        <Button
                          variant="outline"
                          size="sm"
                          className="cursor-pointer"
                          onClick={() => void handleRevoke(grant)}
                        >
                          {t('admin.bots.acl.revoke')}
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
        assetLabel={t('admin.bots.transfer.assetLabel', {
          name: detail?.name || detail?.slug || '',
        })}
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
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const softPercent = Math.round(defaults.budget.soft_ratio * 100)
  return (
    <div className="space-y-3 rounded-md border border-dashed p-3">
      <h4 className="text-xs font-medium text-foreground">
        {t('admin.bots.policy.title')}
        <span className="ml-1 font-normal text-muted-foreground">
          {t('admin.bots.policy.inheritHint')}
        </span>
      </h4>

      <div className="grid gap-2 md:grid-cols-2">
        <PolicyInput
          label={t('admin.bots.policy.perTurnTokens')}
          ariaLabel={t('admin.bots.policy.perTurnTokensAria')}
          value={budget.perTurnTokens}
          inherited={defaults.budget.per_turn.tokens}
          onChange={(value) => onBudgetChange({ perTurnTokens: value })}
        />
        <PolicyInput
          label={t('admin.bots.policy.perTurnCost')}
          ariaLabel={t('admin.bots.policy.perTurnCostAria')}
          value={budget.perTurnCost}
          inherited={defaults.budget.per_turn.cost}
          onChange={(value) => onBudgetChange({ perTurnCost: value })}
        />
        <PolicyInput
          label={t('admin.bots.policy.sessionTokens')}
          ariaLabel={t('admin.bots.policy.sessionTokensAria')}
          value={budget.sessionTokens}
          inherited={defaults.budget.session.tokens}
          onChange={(value) => onBudgetChange({ sessionTokens: value })}
        />
        <PolicyInput
          label={t('admin.bots.policy.sessionCost')}
          ariaLabel={t('admin.bots.policy.sessionCostAria')}
          value={budget.sessionCost}
          inherited={defaults.budget.session.cost}
          onChange={(value) => onBudgetChange({ sessionCost: value })}
        />
        <PolicyInput
          label={t('admin.bots.policy.inputPrice')}
          ariaLabel={t('admin.bots.policy.inputPriceAria')}
          value={budget.inputPrice}
          inherited={defaults.budget.input_price_per_1k}
          onChange={(value) => onBudgetChange({ inputPrice: value })}
        />
        <PolicyInput
          label={t('admin.bots.policy.outputPrice')}
          ariaLabel={t('admin.bots.policy.outputPriceAria')}
          value={budget.outputPrice}
          inherited={defaults.budget.output_price_per_1k}
          onChange={(value) => onBudgetChange({ outputPrice: value })}
        />
        <label className="block text-xs text-muted-foreground space-y-1">
          <span>{t('admin.bots.policy.budgetMode')}</span>
          <Select
            value={budget.mode}
            onValueChange={(value) => onBudgetChange({ mode: value as BudgetForm['mode'] })}
          >
            <SelectTrigger ariaLabel={t('admin.bots.policy.budgetMode')} className={INPUT_CLASS}>
              <SelectValue
                placeholder={t(
                  budget.mode === 'observe'
                    ? 'admin.bots.policy.modeObserve'
                    : budget.mode === 'enforce'
                      ? 'admin.bots.policy.modeEnforce'
                      : 'admin.bots.policy.inherit',
                )}
              />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="inherit">{t('admin.bots.policy.inherit')}</SelectItem>
              <SelectItem value="observe">{t('admin.bots.policy.modeObserve')}</SelectItem>
              <SelectItem value="enforce">{t('admin.bots.policy.modeEnforce')}</SelectItem>
            </SelectContent>
          </Select>
          <span>
            {t('admin.bots.policy.current', {
              value: displayWithInheritance(
                budget.mode === 'inherit' ? '' : budget.mode,
                defaults.budget.mode,
              ),
            })}
          </span>
        </label>
        <PolicyInput
          label={t('admin.bots.policy.canaryPercent')}
          ariaLabel={t('admin.bots.policy.canaryPercentAria')}
          value={budget.canaryPercent}
          inherited={defaults.budget.canary_percent}
          onChange={(value) => onBudgetChange({ canaryPercent: value })}
        />
      </div>
      <p className="text-xs text-muted-foreground">
        {t('admin.bots.policy.budgetSummary', {
          enabled: defaults.budget.enabled
            ? t('admin.bots.policy.enabledOn')
            : t('admin.bots.policy.enabledOff'),
          softPercent,
        })}
      </p>

      <div className="space-y-2 rounded-md bg-muted/30 p-2">
        <div className="grid gap-2 md:grid-cols-2">
          <label className="block text-xs text-muted-foreground space-y-1">
            <span>{t('admin.bots.policy.approvalMode')}</span>
            <Select
              value={approval.mode}
              onValueChange={(value) => onApprovalChange({ mode: value as ApprovalForm['mode'] })}
            >
              <SelectTrigger
                ariaLabel={t('admin.bots.policy.approvalModeAria')}
                className={INPUT_CLASS}
              >
                <SelectValue
                  placeholder={t(
                    approval.mode === 'ask'
                      ? 'admin.bots.policy.modeAsk'
                      : approval.mode === 'deny'
                        ? 'admin.bots.policy.modeDeny'
                        : approval.mode === 'allow'
                          ? 'admin.bots.policy.modeAllow'
                          : 'admin.bots.policy.inherit',
                  )}
                />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="inherit">{t('admin.bots.policy.inherit')}</SelectItem>
                <SelectItem value="ask">{t('admin.bots.policy.modeAsk')}</SelectItem>
                <SelectItem value="deny">{t('admin.bots.policy.modeDeny')}</SelectItem>
                <SelectItem value="allow">{t('admin.bots.policy.modeAllow')}</SelectItem>
              </SelectContent>
            </Select>
            <span>
              {t('admin.bots.policy.current', {
                value: displayWithInheritance(
                  approval.mode === 'inherit' ? '' : approval.mode,
                  defaults.approval.mode,
                ),
              })}
            </span>
          </label>
          <PolicyInput
            label={t('admin.bots.policy.approvalCanary')}
            ariaLabel={t('admin.bots.policy.approvalCanaryAria')}
            value={approval.canaryPercent}
            inherited={defaults.approval.canary_percent}
            onChange={(value) => onApprovalChange({ canaryPercent: value })}
          />
        </div>
        <p className="text-xs text-muted-foreground">
          {t('admin.bots.policy.approvalSummary', {
            tools:
              defaults.approval.enforce_tools.join(', ') ||
              t('admin.bots.policy.notConfigured'),
          })}
        </p>
        <div className="space-y-2">
          {approval.rules.map((rule, index) => (
            <div key={index} className="flex flex-wrap items-center gap-2">
              <input
                aria-label={t('admin.bots.policy.ruleMatchAria', { index })}
                className={`${INPUT_CLASS} flex-1 min-w-40`}
                placeholder={t('admin.bots.policy.ruleMatchPlaceholder')}
                value={rule.match}
                onChange={(e) => {
                  const rules = [...approval.rules]
                  rules[index] = { ...rules[index], match: e.target.value }
                  onApprovalChange({ rules })
                }}
              />
              <Select
                value={rule.effect}
                onValueChange={(value) => {
                  const rules = [...approval.rules]
                  rules[index] = { ...rules[index], effect: value as ApprovalEffect }
                  onApprovalChange({ rules })
                }}
              >
                <SelectTrigger
                  ariaLabel={t('admin.bots.policy.ruleEffectAria', { index })}
                  className="w-auto shrink-0"
                >
                  <SelectValue placeholder={rule.effect} />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="allow">allow</SelectItem>
                  <SelectItem value="ask">ask</SelectItem>
                  <SelectItem value="deny">deny</SelectItem>
                </SelectContent>
              </Select>
              <Button
                variant="outline"
                size="sm"
                className="cursor-pointer"
                aria-label={t('admin.bots.policy.ruleDeleteAria', { index })}
                onClick={() => onApprovalChange({
                  rules: approval.rules.filter((_, i) => i !== index),
                })}
              >
                {t('common.delete')}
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
            {t('admin.bots.policy.addRule')}
          </Button>
        </div>
      </div>

      {errors.length > 0 && (
        <ul
          role="alert"
          aria-label={t('admin.bots.policy.errorsAria')}
          className={cn('space-y-1 text-xs text-destructive', motionEnabled && 'motion-fade-up')}
        >
          {errors.map((message, index) => (
            <li
              key={message}
              className={cn(motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >· {message}</li>
          ))}
        </ul>
      )}

      <div
        aria-label={t('admin.bots.policy.changesAria')}
        className="space-y-1 text-xs text-muted-foreground"
      >
        <p className="font-medium text-foreground">
          {changes.length > 0
            ? t('admin.bots.policy.changesCount', { count: changes.length })
            : t('admin.bots.policy.changesNone')}
        </p>
        {changes.length > 0 && (
          <ul className={cn('space-y-0.5', motionEnabled && 'motion-fade-up')}>
            {changes.map((change, index) => (
              <li
                key={change.key}
                className={cn('text-xs', motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                {t('admin.bots.policy.changeItem', {
                  key: change.key,
                  before: change.before,
                  after: change.after,
                })}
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
  const { t } = useI18n()
  return (
    <label className="block text-xs text-muted-foreground space-y-1">
      <span>{label}</span>
      <input
        aria-label={ariaLabel}
        className={INPUT_CLASS}
        value={value}
        placeholder={t('admin.bots.policy.inheritValue', { value: inherited })}
        onChange={(e) => onChange(e.target.value)}
      />
      <span>{displayWithInheritance(value, inherited)}</span>
    </label>
  )
}
