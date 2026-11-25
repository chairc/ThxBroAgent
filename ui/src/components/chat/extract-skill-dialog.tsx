'use client'

import { useCallback, useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { skillCenterApi, type ExtractDraft, type SkillItem } from '@/lib/api/skill-center'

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
      setError(e instanceof Error ? e.message : '生成技能草稿失败')
    } finally {
      setLoading(false)
    }
  }, [sessionId, messageId])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 打开弹窗时按需拉取草稿(外部请求回调更新状态)
    if (open) void load()
  }, [open, load])

  const handleSave = async () => {
    if (!draft) return
    if (!draft.name.trim() || !draft.description.trim() || !draft.content.trim()) {
      toast.error('请补全技能名称、描述和正文')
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
      toast.success('技能已保存到「我创建的」', {
        action: { label: '打开技能中心', onClick: () => router.push('/skills') },
      })
      onSaved?.(skill)
      onOpenChange(false)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[88vh] max-w-[720px] flex-col">
        <DialogHeader>
          <DialogTitle>提炼为技能</DialogTitle>
        </DialogHeader>
        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
          {loading && <p className="py-8 text-center text-sm text-muted-foreground">正在整理技能草稿…</p>}
          {!loading && error && (
            <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
              <p>{error}</p>
              <p className="mt-1 text-xs">内容不足时不会自动入库，可换一条更完整的回答再试。</p>
            </div>
          )}
          {draft && (
            <>
              <Input
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                placeholder="技能名（小写字母/数字/连字符）"
                maxLength={64}
              />
              <Input
                value={draft.description}
                onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                placeholder="一句话描述（60字符内）"
                maxLength={60}
              />
              <Textarea
                value={draft.content}
                onChange={(e) => setDraft({ ...draft, content: e.target.value })}
                rows={16}
                className="font-mono text-xs"
              />
              {draft.warnings.length > 0 && (
                <div className="rounded bg-amber-500/10 p-2 text-xs text-amber-700">
                  {draft.warnings.map((w) => <p key={w}>{w}</p>)}
                </div>
              )}
            </>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>取消</Button>
          <Button onClick={() => void handleSave()} disabled={!draft || saving || loading}>
            {saving ? '保存中…' : '确认保存'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
