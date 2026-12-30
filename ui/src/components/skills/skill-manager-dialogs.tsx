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

import { useRef, type ChangeEvent, type Dispatch, type InputHTMLAttributes, type SetStateAction } from 'react'
import { PackagePlus, Upload } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { MarkdownContent } from '@/components/markdown/markdown-content'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type {
  PackageParseResult,
  SkillAssetItem,
  SkillItem,
  SkillVersionItem,
} from '@/lib/api/skill-center'

/** 技能创建/编辑表单状态 */
export type FormState = {
  mode: 'create' | 'edit'
  skillId?: string
  name: string
  description: string
  content: string
  category: string
  tags: string
}

/** 技能详情弹窗数据: 技能正文与版本/资源清单 */
export type SkillDetail = {
  skill: SkillItem
  versions: SkillVersionItem[]
  assets: SkillAssetItem[]
}

/** 公开审核状态→提示文案 i18n key(未知状态回退 draft) */
const REVIEW_HINT_KEYS: Readonly<Record<string, MessageKey | undefined>> = {
  pending: 'skills.manager.detail.hint.pending',
  approved: 'skills.manager.detail.hint.approved',
  rejected: 'skills.manager.detail.hint.rejected',
  draft: 'skills.manager.detail.hint.draft',
}

/**
 * 解析公开审核状态对应的提示文案 key
 *
 * Args:
 *   status: 技能公开审核状态
 *
 * Returns:
 *   提示文案的 i18n key; 未知或缺失状态回退草稿提示
 */
export function resolveReviewHintKey(status?: string): MessageKey {
  return REVIEW_HINT_KEYS[status ?? ''] ?? 'skills.manager.detail.hint.draft'
}

type SkillDetailDialogProps = {
  detail: SkillDetail | null
  loading: boolean
  versionContent: Record<string, string>
  canWrite: boolean
  canManage: (skill: SkillItem) => boolean
  scopeLabels: Record<string, string>
  sourceLabels: Record<string, string>
  reviewStatusLabels: Record<string, string>
  statsLabel: (skill: SkillItem) => string
  onClose: () => void
  onLoadVersionContent: (skillId: string, versionId: string) => void
  onRollback: (versionId: string) => void
  onSubmitReview: (skill: SkillItem) => void
}

/** 技能详情弹窗: 展示正文、公开审核状态、资源清单与版本历史 */
function SkillDetailDialog({
  detail,
  loading,
  versionContent,
  canWrite,
  canManage,
  scopeLabels,
  sourceLabels,
  reviewStatusLabels,
  statsLabel,
  onClose,
  onLoadVersionContent,
  onRollback,
  onSubmitReview,
}: Readonly<SkillDetailDialogProps>) {
  const { t } = useI18n()
  return (
    <Dialog open={detail !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="flex max-h-[88vh] max-w-[760px] flex-col">
        <DialogHeader>
          <DialogTitle className="font-mono">{detail?.skill.name}</DialogTitle>
        </DialogHeader>
        {loading ? (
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
                {t(resolveReviewHintKey(detail.skill.review_status))}
              </p>
              {canWrite && canManage(detail.skill) && detail.skill.review_status !== 'pending' && (
                <Button
                  size="sm"
                  className="h-7 px-2"
                  onClick={() => onSubmitReview(detail.skill)}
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
                        onClick={() => onLoadVersionContent(detail.skill.skill_id, v.version_id)}
                      >
                        {t('skills.manager.detail.viewContent')}
                      </Button>
                      {canWrite && canManage(detail.skill) && v.version_no !== detail.skill.current_version_no && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-6 px-2 text-xs"
                          onClick={() => onRollback(v.version_id)}
                        >
                          {t('skills.manager.detail.rollbackTo')}
                        </Button>
                      )}
                    </div>
                    {versionContent[v.version_id] && (
                      <pre className="mt-2 max-h-56 overflow-y-auto whitespace-pre-wrap break-words rounded bg-muted p-2 text-xs">
                        {versionContent[v.version_id]}
                      </pre>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        ) : null}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>{t('skills.manager.detail.close')}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

type SkillFormDialogProps = {
  form: FormState | null
  saving: boolean
  setForm: Dispatch<SetStateAction<FormState | null>>
  onSubmit: () => void
}

/** 技能创建/编辑弹窗 */
function SkillFormDialog({ form, saving, setForm, onSubmit }: Readonly<SkillFormDialogProps>) {
  const { t } = useI18n()
  return (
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
          <Button onClick={() => void onSubmit()} disabled={saving}>
            {saving ? t('skills.manager.form.saving') : form?.mode === 'edit' ? t('skills.manager.form.saveNewVersion') : t('skills.manager.form.saveSkill')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

type SkillUploadDialogProps = {
  open: boolean
  parsing: boolean
  parsed: PackageParseResult | null
  uploadSaving: boolean
  setUploadOpen: Dispatch<SetStateAction<boolean>>
  setUploadFiles: Dispatch<SetStateAction<File[]>>
  setParsed: Dispatch<SetStateAction<PackageParseResult | null>>
  onPickFiles: (files: File[]) => void
  onSave: () => void
}

/** 技能包上传弹窗: 解析校验结果确认后再保存 */
function SkillUploadDialog({
  open,
  parsing,
  parsed,
  uploadSaving,
  setUploadOpen,
  setUploadFiles,
  setParsed,
  onPickFiles,
  onSave,
}: Readonly<SkillUploadDialogProps>) {
  const { t } = useI18n()
  const uploadInputRef = useRef<HTMLInputElement>(null)
  const uploadDirRef = useRef<HTMLInputElement>(null)

  /** 文件选择后清空 input 值, 允许重复选择同一文件 */
  const handleFilesSelected = (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || [])
    e.target.value = ''
    void onPickFiles(files)
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { setUploadOpen(next); if (!next) { setUploadFiles([]); setParsed(null) } }}>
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
            onChange={handleFilesSelected}
          />
          <input
            ref={uploadDirRef}
            type="file"
            multiple
            className="hidden"
            onChange={handleFilesSelected}
            {...({ webkitdirectory: '', directory: '' } as InputHTMLAttributes<HTMLInputElement>)}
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
          <Button onClick={() => void onSave()} disabled={!parsed?.valid || uploadSaving || parsing}>
            {uploadSaving ? t('skills.manager.form.saving') : t('skills.manager.upload.confirm')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

type SkillManagerDialogsProps = {
  detail: SkillDetail | null
  detailLoading: boolean
  detailVersionContent: Record<string, string>
  canWrite: boolean
  canManage: (skill: SkillItem) => boolean
  scopeLabels: Record<string, string>
  sourceLabels: Record<string, string>
  reviewStatusLabels: Record<string, string>
  statsLabel: (skill: SkillItem) => string
  onCloseDetail: () => void
  onLoadVersionContent: (skillId: string, versionId: string) => void
  onRollback: (versionId: string) => void
  onRequestReview: (skill: SkillItem) => void
  form: FormState | null
  saving: boolean
  setForm: Dispatch<SetStateAction<FormState | null>>
  onSubmitForm: () => void
  uploadOpen: boolean
  uploadParsing: boolean
  parsed: PackageParseResult | null
  uploadSaving: boolean
  setUploadOpen: Dispatch<SetStateAction<boolean>>
  setUploadFiles: Dispatch<SetStateAction<File[]>>
  setParsed: Dispatch<SetStateAction<PackageParseResult | null>>
  onUploadPickFiles: (files: File[]) => void
  onUploadSave: () => void
  pendingDelete: SkillItem | null
  deleting: boolean
  setPendingDelete: Dispatch<SetStateAction<SkillItem | null>>
  onConfirmDelete: () => void
  pendingReview: SkillItem | null
  reviewSubmitting: boolean
  setPendingReview: Dispatch<SetStateAction<SkillItem | null>>
  onConfirmReview: () => void
}

/**
 * 技能中心弹窗集合
 *
 * 承载详情、创建/编辑、上传技能包与删除/公开审核确认弹窗；状态与请求由
 * `SkillManager` 持有，本模块只负责展示与转发交互回调。
 */
export function SkillManagerDialogs({
  detail,
  detailLoading,
  detailVersionContent,
  canWrite,
  canManage,
  scopeLabels,
  sourceLabels,
  reviewStatusLabels,
  statsLabel,
  onCloseDetail,
  onLoadVersionContent,
  onRollback,
  onRequestReview,
  form,
  saving,
  setForm,
  onSubmitForm,
  uploadOpen,
  uploadParsing,
  parsed,
  uploadSaving,
  setUploadOpen,
  setUploadFiles,
  setParsed,
  onUploadPickFiles,
  onUploadSave,
  pendingDelete,
  deleting,
  setPendingDelete,
  onConfirmDelete,
  pendingReview,
  reviewSubmitting,
  setPendingReview,
  onConfirmReview,
}: Readonly<SkillManagerDialogsProps>) {
  const { t } = useI18n()
  return (
    <>
      {/* 详情/版本 */}
      <SkillDetailDialog
        detail={detail}
        loading={detailLoading}
        versionContent={detailVersionContent}
        canWrite={canWrite}
        canManage={canManage}
        scopeLabels={scopeLabels}
        sourceLabels={sourceLabels}
        reviewStatusLabels={reviewStatusLabels}
        statsLabel={statsLabel}
        onClose={onCloseDetail}
        onLoadVersionContent={onLoadVersionContent}
        onRollback={onRollback}
        onSubmitReview={onRequestReview}
      />

      {/* 创建/编辑 */}
      <SkillFormDialog form={form} saving={saving} setForm={setForm} onSubmit={onSubmitForm} />

      {/* 上传技能包 */}
      <SkillUploadDialog
        open={uploadOpen}
        parsing={uploadParsing}
        parsed={parsed}
        uploadSaving={uploadSaving}
        setUploadOpen={setUploadOpen}
        setUploadFiles={setUploadFiles}
        setParsed={setParsed}
        onPickFiles={onUploadPickFiles}
        onSave={onUploadSave}
      />

      <ConfirmDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        title={t('skills.manager.delete.title')}
        description={t('skills.manager.delete.description', { name: pendingDelete?.name ?? '' })}
        confirmText={t('common.confirmDelete')}
        cancelText={t('common.cancel')}
        loading={deleting}
        onConfirm={onConfirmDelete}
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
        onConfirm={onConfirmReview}
      />
    </>
  )
}
