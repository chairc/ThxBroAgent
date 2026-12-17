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

import { useCallback, useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { skillCenterApi, type ExtractDraft, type SkillItem } from '@/lib/api/skill-center'
import { useI18n } from '@/i18n/provider'

type ExtractSkillDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  sessionId: string
  messageId: string
  onSaved?: (skill: SkillItem) => void
}>

/**
 * 从优秀回答提炼技能
 *
 * 流程: 用户主动点击 → 后端校验会话归属并生成草稿(不保存) →
 * 前端展示可编辑名称/描述/正文 → 用户确认后保存为个人技能。
 * 不依据点赞/会话结束/模型判断自动入库。
 */
export function ExtractSkillDialog({
  open,
  onOpenChange,
  sessionId,
  messageId,
  onSaved,
}: ExtractSkillDialogProps) {
  const router = useRouter()
  const { t } = useI18n()
  const [draft, setDraft] = useState<ExtractDraft | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    if (!sessionId) return
    setLoading(true)
    setError('')
    setDraft(null)
    try {
      const data = await skillCenterApi.extractDraft(sessionId, messageId)
      setDraft(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : t('chat.extractSkill.draftFailed'))
    } finally {
      setLoading(false)
    }
  }, [sessionId, messageId, t])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 打开弹窗时按需拉取草稿(外部请求回调更新状态)
    if (open) void load()
  }, [open, load])

  const handleSave = async () => {
    if (!draft) return
    if (!draft.name.trim() || !draft.description.trim() || !draft.content.trim()) {
      toast.error(t('chat.extractSkill.incomplete'))
      return
    }
    setSaving(true)
    try {
      const skill = await skillCenterApi.saveDraft({
        session_id: sessionId,
        message_id: messageId,
        name: draft.name.trim(),
        description: draft.description.trim(),
        content: draft.content,
      })
      toast.success(t('chat.extractSkill.savedToast'), {
        action: { label: t('chat.extractSkill.openCenter'), onClick: () => router.push('/skills') },
      })
      onSaved?.(skill)
      onOpenChange(false)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('chat.extractSkill.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[88vh] max-w-[720px] flex-col">
        <DialogHeader>
          <DialogTitle>{t('chat.extractSkill.title')}</DialogTitle>
        </DialogHeader>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
          {loading && <p className="py-8 text-center text-sm text-muted-foreground">{t('chat.extractSkill.preparing')}</p>}
          {!loading && error && (
            <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
              <p>{error}</p>
              <p className="mt-1 text-xs">{t('chat.extractSkill.notEnoughContent')}</p>
            </div>
          )}
          {draft && (
            <>
              <Input
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                placeholder={t('chat.extractSkill.namePlaceholder')}
                maxLength={64}
              />
              <Input
                value={draft.description}
                onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                placeholder={t('chat.extractSkill.descriptionPlaceholder')}
                maxLength={60}
              />
              <Textarea
                value={draft.content}
                onChange={(e) => setDraft({ ...draft, content: e.target.value })}
                rows={16}
                className="font-mono text-xs"
              />
              {draft.warnings.length > 0 && (
                <div className="rounded bg-warning-500/10 p-2 text-xs text-warning-700">
                  {draft.warnings.map((w) => <p key={w}>{w}</p>)}
                </div>
              )}
            </>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>{t('common.cancel')}</Button>
          <Button onClick={() => void handleSave()} disabled={!draft || saving || loading}>
            {saving ? t('chat.extractSkill.saving') : t('chat.extractSkill.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
