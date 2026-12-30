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

/**
 * Bot 管理 - 选中 Bot 详情面板
 *
 * 承载当前选中 Bot 的详情概览、版本管理与 ACL 授权区域的展示与交互回调转发；
 * 列表、创建表单、状态与请求仍由 BotManagement 持有，本模块只负责详情面板展示，
 * 并导出列表与详情共用的状态徽标、错误态与可见性文案映射。
 */
import type { CSSProperties } from 'react'
import { ArrowRightLeft } from 'lucide-react'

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
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import type { MessageKey } from '@/i18n/types'
import { cn } from '@/lib/utils'
import type {
  AdminBot,
  AdminBotAclGrant,
  AdminBotVersion,
} from '@/lib/api'
import {
  EMPTY_RUNTIME_DEFAULTS,
  buildApprovalConfig,
  buildBudgetConfig,
  diffRuntimeConfig,
  displayWithInheritance,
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

export const VISIBILITY_META: Record<AdminBot['visibility'], MessageKey> = {
  private: 'admin.bots.visibility.private',
  team: 'admin.bots.visibility.team',
  public: 'admin.bots.visibility.public',
}

const PERMISSION_META: Record<AdminBotAclGrant['permission'], MessageKey> = {
  view: 'admin.bots.permission.view',
  use: 'admin.bots.permission.use',
  manage: 'admin.bots.permission.manage',
}

const INPUT_CLASS =
  'w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground'

/** 版本草稿编辑态 */
export type VersionDraft = {
  versionId: string
  systemPrompt: string
  modelName: string
}

/** 统一错误态：错误文案 + 重试按钮（不显示为空列表） */
export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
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

export function StatusBadge({ bot }: { bot: AdminBot }) {
  const { t } = useI18n()
  const meta = STATUS_META[bot.status]
  return (
    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${meta.tone}`}>
      {t(meta.labelKey)}
    </span>
  )
}

type BotDetailPanelProps = {
  selectedId: string | null
  detail: AdminBot | null
  detailLoading: boolean
  detailError: string | null
  canManageSelected: boolean
  canOperateSelected: boolean
  canTransfer: boolean
  versions: AdminBotVersion[]
  versionsLoading: boolean
  versionsError: string | null
  versionsRefreshing: boolean
  grants: AdminBotAclGrant[]
  aclLoading: boolean
  aclError: string | null
  grantForm: AdminBotAclGrant
  granting: boolean
  runtimeDefaults: RuntimeDefaults | null
  versionDraft: VersionDraft | null
  savingVersion: boolean
  budgetForm: BudgetForm
  approvalForm: ApprovalForm
  formErrors: string[]
  onRetryDetail: () => void
  onRefreshVersions: () => void
  onRetryVersions: () => void
  onCreateVersion: () => void
  onEditDraft: (version: AdminBotVersion) => void
  onDraftChange: (draft: VersionDraft) => void
  onSaveDraft: () => void
  onCancelDraft: () => void
  onPublish: (versionId: string) => void
  onSwitchActive: (versionId: string) => void
  onStatus: (status: 'active' | 'disabled' | 'archived') => void
  onOpenTransfer: () => void
  onBudgetChange: (patch: Partial<BudgetForm>) => void
  onApprovalChange: (patch: Partial<ApprovalForm>) => void
  onGrantFormChange: (form: AdminBotAclGrant) => void
  onGrant: () => void
  onRevoke: (grant: AdminBotAclGrant) => void
  onRetryAcl: () => void
}

/**
 * 选中 Bot 的详情面板
 *
 * 按「未选择 → 首次加载 → 错误 → 详情」顺序短路返回（guard clause），
 * 详情就绪后再渲染详情概览、版本管理与 ACL 授权区域。
 */
export function BotDetailPanel({
  selectedId,
  detail,
  detailLoading,
  detailError,
  canManageSelected,
  canOperateSelected,
  canTransfer,
  versions,
  versionsLoading,
  versionsError,
  versionsRefreshing,
  grants,
  aclLoading,
  aclError,
  grantForm,
  granting,
  runtimeDefaults,
  versionDraft,
  savingVersion,
  budgetForm,
  approvalForm,
  formErrors,
  onRetryDetail,
  onRefreshVersions,
  onRetryVersions,
  onCreateVersion,
  onEditDraft,
  onDraftChange,
  onSaveDraft,
  onCancelDraft,
  onPublish,
  onSwitchActive,
  onStatus,
  onOpenTransfer,
  onBudgetChange,
  onApprovalChange,
  onGrantFormChange,
  onGrant,
  onRevoke,
  onRetryAcl,
}: BotDetailPanelProps) {
  const { t } = useI18n()
  if (!selectedId) {
    return (
      <div className="rounded-lg border bg-card p-8 text-center text-sm text-muted-foreground">
        {t('admin.bots.detail.selectPrompt')}
      </div>
    )
  }
  if (detailLoading && !detail) {
    return (
      <div className="rounded-lg border bg-card p-8 text-center text-sm text-muted-foreground">
        {t('admin.bots.loading')}
      </div>
    )
  }
  if (detailError) {
    return (
      <div className="rounded-lg border bg-card p-4">
        <ErrorState message={detailError} onRetry={onRetryDetail} />
      </div>
    )
  }
  if (!detail) return null

  return (
    <>
      {/* 详情 */}
      <BotDetailOverview
        detail={detail}
        canManageSelected={canManageSelected}
        canOperateSelected={canOperateSelected}
        canTransfer={canTransfer}
        onStatus={onStatus}
        onOpenTransfer={onOpenTransfer}
      />

      {/* 版本 */}
      <BotVersionsSection
        versions={versions}
        versionsLoading={versionsLoading}
        versionsError={versionsError}
        versionsRefreshing={versionsRefreshing}
        activeVersionId={detail.active_version_id}
        canManageSelected={canManageSelected}
        runtimeDefaults={runtimeDefaults}
        versionDraft={versionDraft}
        savingVersion={savingVersion}
        budgetForm={budgetForm}
        approvalForm={approvalForm}
        formErrors={formErrors}
        onRefreshVersions={onRefreshVersions}
        onRetryVersions={onRetryVersions}
        onCreateVersion={onCreateVersion}
        onEditDraft={onEditDraft}
        onDraftChange={onDraftChange}
        onSaveDraft={onSaveDraft}
        onCancelDraft={onCancelDraft}
        onPublish={onPublish}
        onSwitchActive={onSwitchActive}
        onBudgetChange={onBudgetChange}
        onApprovalChange={onApprovalChange}
      />

      {/* ACL：仅配置管理者可见，管理员查看他人 Bot 时不展示 */}
      {canManageSelected && (
        <BotAclSection
          grants={grants}
          aclLoading={aclLoading}
          aclError={aclError}
          grantForm={grantForm}
          granting={granting}
          onGrantFormChange={onGrantFormChange}
          onGrant={onGrant}
          onRevoke={onRevoke}
          onRetryAcl={onRetryAcl}
        />
      )}
    </>
  )
}

type BotDetailOverviewProps = {
  detail: AdminBot
  canManageSelected: boolean
  canOperateSelected: boolean
  canTransfer: boolean
  onStatus: (status: 'active' | 'disabled' | 'archived') => void
  onOpenTransfer: () => void
}

/** 详情概览：名称/标识/状态/描述/生效版本与启停、归档、转移入口 */
function BotDetailOverview({
  detail,
  canManageSelected,
  canOperateSelected,
  canTransfer,
  onStatus,
  onOpenTransfer,
}: BotDetailOverviewProps) {
  const { t } = useI18n()
  return (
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
                  onClick={() => onStatus('active')}
                >
                  {t('admin.bots.action.enable')}
                </Button>
              )}
              <Button
                variant="outline"
                size="sm"
                className="cursor-pointer"
                disabled={detail.status === 'disabled' || detail.status === 'archived'}
                onClick={() => onStatus('disabled')}
              >
                {t('admin.bots.action.disable')}
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="cursor-pointer"
                disabled={detail.status === 'archived'}
                onClick={() => onStatus('archived')}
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
              onClick={onOpenTransfer}
            >
              <ArrowRightLeft className="mr-1 h-3.5 w-3.5" />
              {t('admin.bots.action.transfer')}
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}

type BotVersionsSectionProps = {
  versions: AdminBotVersion[]
  versionsLoading: boolean
  versionsError: string | null
  versionsRefreshing: boolean
  activeVersionId: string | null
  canManageSelected: boolean
  runtimeDefaults: RuntimeDefaults | null
  versionDraft: VersionDraft | null
  savingVersion: boolean
  budgetForm: BudgetForm
  approvalForm: ApprovalForm
  formErrors: string[]
  onRefreshVersions: () => void
  onRetryVersions: () => void
  onCreateVersion: () => void
  onEditDraft: (version: AdminBotVersion) => void
  onDraftChange: (draft: VersionDraft) => void
  onSaveDraft: () => void
  onCancelDraft: () => void
  onPublish: (versionId: string) => void
  onSwitchActive: (versionId: string) => void
  onBudgetChange: (patch: Partial<BudgetForm>) => void
  onApprovalChange: (patch: Partial<ApprovalForm>) => void
}

/** 版本管理区：版本列表三态、草稿创建/编辑（含预算审批策略）与发布/切换生效 */
function BotVersionsSection({
  versions,
  versionsLoading,
  versionsError,
  versionsRefreshing,
  activeVersionId,
  canManageSelected,
  runtimeDefaults,
  versionDraft,
  savingVersion,
  budgetForm,
  approvalForm,
  formErrors,
  onRefreshVersions,
  onRetryVersions,
  onCreateVersion,
  onEditDraft,
  onDraftChange,
  onSaveDraft,
  onCancelDraft,
  onPublish,
  onSwitchActive,
  onBudgetChange,
  onApprovalChange,
}: BotVersionsSectionProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  return (
    <div className="rounded-lg border bg-card p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium">{t('admin.bots.versions.title')}</h3>
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            className="cursor-pointer"
            disabled={versionsRefreshing}
            onClick={() => onRefreshVersions()}
          >
            <RefreshIcon spinning={versionsRefreshing} className="mr-1 h-3.5 w-3.5" />
            {t('admin.bots.action.refresh')}
          </Button>
          {canManageSelected && (
            <Button
              size="sm"
              className="cursor-pointer"
              onClick={() => onCreateVersion()}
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
        <ErrorState message={versionsError} onRetry={onRetryVersions} />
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
                {version.id === activeVersionId && (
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
                        onClick={() => onEditDraft(version)}
                      >
                        {t('admin.bots.versions.editDraft')}
                      </Button>
                      <Button
                        size="sm"
                        className="cursor-pointer"
                        onClick={() => onPublish(version.id)}
                      >
                        {t('admin.bots.versions.publish')}
                      </Button>
                    </>
                  ) : (
                    <Button
                      variant="outline"
                      size="sm"
                      className="cursor-pointer"
                      disabled={version.id === activeVersionId}
                      onClick={() => onSwitchActive(version.id)}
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
                      onChange={(e) => onDraftChange({
                        ...versionDraft, modelName: e.target.value,
                      })}
                    />
                  </label>
                  <label className="block text-xs text-muted-foreground space-y-1">
                    <span>{t('admin.bots.form.systemPromptField')}</span>
                    <textarea
                      className="w-full rounded-md border bg-background px-3 py-2 text-sm text-foreground min-h-24"
                      value={versionDraft.systemPrompt}
                      onChange={(e) => onDraftChange({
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
                    onBudgetChange={onBudgetChange}
                    onApprovalChange={onApprovalChange}
                  />
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      className="cursor-pointer"
                      disabled={savingVersion}
                      onClick={() => onSaveDraft()}
                    >
                      {savingVersion
                        ? t('admin.bots.versions.savingDraft')
                        : t('admin.bots.versions.saveDraft')}
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      className="cursor-pointer"
                      onClick={() => onCancelDraft()}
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
  )
}

type BotAclSectionProps = {
  grants: AdminBotAclGrant[]
  aclLoading: boolean
  aclError: string | null
  grantForm: AdminBotAclGrant
  granting: boolean
  onGrantFormChange: (form: AdminBotAclGrant) => void
  onGrant: () => void
  onRevoke: (grant: AdminBotAclGrant) => void
  onRetryAcl: () => void
}

/** ACL 授权区：授权表单、授权列表三态与撤销入口 */
function BotAclSection({
  grants,
  aclLoading,
  aclError,
  grantForm,
  granting,
  onGrantFormChange,
  onGrant,
  onRevoke,
  onRetryAcl,
}: BotAclSectionProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  return (
    <div className="rounded-lg border bg-card p-4 space-y-3">
      <h3 className="text-sm font-medium">{t('admin.bots.acl.title')}</h3>
      <div className="grid gap-2 md:grid-cols-4">
        <Select
          value={grantForm.subject_type}
          onValueChange={(value) => onGrantFormChange({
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
          onChange={(e) => onGrantFormChange({ ...grantForm, subject_id: e.target.value })}
        />
        <Select
          value={grantForm.permission}
          onValueChange={(value) => onGrantFormChange({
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
        <Button className="cursor-pointer" disabled={granting} onClick={() => onGrant()}>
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
        <ErrorState message={aclError} onRetry={onRetryAcl} />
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
                onClick={() => onRevoke(grant)}
              >
                {t('admin.bots.acl.revoke')}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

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
