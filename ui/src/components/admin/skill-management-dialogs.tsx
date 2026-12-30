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

import type { CSSProperties, Dispatch, SetStateAction } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import type { SkillAssetItem, SkillItem } from '@/lib/api/skill-center'
import { cn } from '@/lib/utils'

/** 编辑对话框状态(打开时按需拉取数据库中的正文) */
export type EditingSkill = {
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

/** 系统技能版本条目 */
export type SystemSkillVersionItem = {
  version_id: string
  version_no: number
  change_note: string
  review_status: string
  created_at: string | null
}

type SkillEditDialogProps = {
  editing: EditingSkill
  editLoading: boolean
  saving: boolean
  setEditing: Dispatch<SetStateAction<EditingSkill>>
  onSaveEdit: () => void
  scopeLabel: (scope: string) => string
}

/** 技能编辑弹窗: 元信息表单与正文/预览双栏 */
function SkillEditDialog({
  editing,
  editLoading,
  saving,
  setEditing,
  onSaveEdit,
  scopeLabel,
}: SkillEditDialogProps) {
  const { t } = useI18n()
  return (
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
                  scope: scopeLabel(editing.scope),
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
          <Button onClick={onSaveEdit} disabled={saving || editLoading || !editing?.content.trim()}>
            {saving ? t('admin.skills.edit.saving') : t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

type SkillDetailDialogProps = {
  detailTarget: SkillItem | null
  setDetailTarget: Dispatch<SetStateAction<SkillItem | null>>
  detail: SkillItem | null
  detailAssets: SkillAssetItem[]
  detailLoading: boolean
  onOpenEdit: (skill: SkillItem) => void | Promise<void>
  canManageSkill: (skill: Pick<SkillItem, 'scope' | 'owner_user_id'>) => boolean
  scopeLabel: (scope: string) => string
  sourceLabel: (value: string) => string
  statusLabel: (value: string) => string
}

/** 技能详情弹窗: 点击卡片标题打开, 展示正文与资源清单 */
function SkillDetailDialog({
  detailTarget,
  setDetailTarget,
  detail,
  detailAssets,
  detailLoading,
  onOpenEdit,
  canManageSkill,
  scopeLabel,
  sourceLabel,
  statusLabel,
}: SkillDetailDialogProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  return (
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
                {scopeLabel(detail.scope)}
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
                if (target) void onOpenEdit(target)
              }}
            >
              {t('admin.skills.management.action.edit')}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

type SkillVersionsDialogProps = {
  versionTarget: SkillItem | null
  setVersionTarget: Dispatch<SetStateAction<SkillItem | null>>
  versions: SystemSkillVersionItem[]
  versionLoading: boolean
  versionContent: Record<string, string>
  onViewVersion: (versionId: string) => void | Promise<void>
  onRollbackVersion: (versionId: string) => void | Promise<void>
  onPublish: () => void | Promise<void>
  canManageSkill: (skill: Pick<SkillItem, 'scope' | 'owner_user_id'>) => boolean
}

/** 技能版本历史弹窗: 查看正文、回滚为当前版本与发布 */
function SkillVersionsDialog({
  versionTarget,
  setVersionTarget,
  versions,
  versionLoading,
  versionContent,
  onViewVersion,
  onRollbackVersion,
  onPublish,
  canManageSkill,
}: SkillVersionsDialogProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  return (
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
                  onClick={() => void onViewVersion(v.version_id)}
                >
                  {t('admin.skills.versions.viewContent')}
                </Button>
                {versionTarget && canManageSkill(versionTarget) && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="mt-1 h-6 px-2 text-xs"
                    onClick={() => void onRollbackVersion(v.version_id)}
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
            <Button onClick={() => void onPublish()}>{t('admin.skills.versions.publish')}</Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

type SkillReportDialogProps = {
  report: Record<string, unknown> | null
  setReport: Dispatch<SetStateAction<Record<string, unknown> | null>>
}

/** 迁移导入报告弹窗: 展示 JSON 摘要 */
function SkillReportDialog({ report, setReport }: SkillReportDialogProps) {
  const { t } = useI18n()
  return (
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
  )
}

type SkillManagementDialogsProps = {
  editing: EditingSkill
  editLoading: boolean
  saving: boolean
  setEditing: Dispatch<SetStateAction<EditingSkill>>
  onSaveEdit: () => void
  detailTarget: SkillItem | null
  setDetailTarget: Dispatch<SetStateAction<SkillItem | null>>
  detail: SkillItem | null
  detailAssets: SkillAssetItem[]
  detailLoading: boolean
  onOpenEdit: (skill: SkillItem) => void | Promise<void>
  versionTarget: SkillItem | null
  setVersionTarget: Dispatch<SetStateAction<SkillItem | null>>
  versions: SystemSkillVersionItem[]
  versionLoading: boolean
  versionContent: Record<string, string>
  onViewVersion: (versionId: string) => void | Promise<void>
  onRollbackVersion: (versionId: string) => void | Promise<void>
  onPublish: () => void | Promise<void>
  report: Record<string, unknown> | null
  setReport: Dispatch<SetStateAction<Record<string, unknown> | null>>
  scopeLabel: (scope: string) => string
  sourceLabel: (value: string) => string
  statusLabel: (value: string) => string
  canManageSkill: (skill: Pick<SkillItem, 'scope' | 'owner_user_id'>) => boolean
}

/**
 * 技能管理弹窗集合
 *
 * 承载编辑、详情、版本历史与迁移导入报告四个弹窗，状态与请求由
 * `SkillManagement` 持有，本模块只负责展示与转发交互回调。
 */
export function SkillManagementDialogs({
  editing,
  editLoading,
  saving,
  setEditing,
  onSaveEdit,
  detailTarget,
  setDetailTarget,
  detail,
  detailAssets,
  detailLoading,
  onOpenEdit,
  versionTarget,
  setVersionTarget,
  versions,
  versionLoading,
  versionContent,
  onViewVersion,
  onRollbackVersion,
  onPublish,
  report,
  setReport,
  scopeLabel,
  sourceLabel,
  statusLabel,
  canManageSkill,
}: SkillManagementDialogsProps) {
  return (
    <>
      <SkillEditDialog
        editing={editing}
        editLoading={editLoading}
        saving={saving}
        setEditing={setEditing}
        onSaveEdit={onSaveEdit}
        scopeLabel={scopeLabel}
      />

      {/* 技能详情: 点击卡片标题打开 */}
      <SkillDetailDialog
        detailTarget={detailTarget}
        setDetailTarget={setDetailTarget}
        detail={detail}
        detailAssets={detailAssets}
        detailLoading={detailLoading}
        onOpenEdit={onOpenEdit}
        canManageSkill={canManageSkill}
        scopeLabel={scopeLabel}
        sourceLabel={sourceLabel}
        statusLabel={statusLabel}
      />

      {/* 版本历史 */}
      <SkillVersionsDialog
        versionTarget={versionTarget}
        setVersionTarget={setVersionTarget}
        versions={versions}
        versionLoading={versionLoading}
        versionContent={versionContent}
        onViewVersion={onViewVersion}
        onRollbackVersion={onRollbackVersion}
        onPublish={onPublish}
        canManageSkill={canManageSkill}
      />

      {/* 迁移导入报告 */}
      <SkillReportDialog report={report} setReport={setReport} />
    </>
  )
}
