'use client'

import { useState } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { toast } from 'sonner'
import { routineApi } from '@/lib/api'

type RoutineCreateDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  onSuccess: () => void
}>

/**
 * 从既有会话蒸馏创建例程对话框
 *
 * 输入: 源会话ID(会话详情页地址栏 sessions/ 后的一串字符,须为本人会话)
 * + 例程名称。后端读取会话末段轨迹经轻量LLM泛化为参数化模板({{槽位}})。
 */
export function RoutineCreateDialog({ open, onOpenChange, onSuccess }: RoutineCreateDialogProps) {
  const [sessionId, setSessionId] = useState('')
  const [name, setName] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // 打开时重置表单: 渲染期比较上一次的 open, 不用 effect 同步
  const [prevOpen, setPrevOpen] = useState(open)
  if (open !== prevOpen) {
    setPrevOpen(open)
    if (open) {
      setSessionId('')
      setName('')
    }
  }

  const handleSubmit = async () => {
    if (!sessionId.trim()) {
      toast.error('请填写来源会话ID')
      return
    }
    if (!name.trim()) {
      toast.error('请填写例程名称')
      return
    }
    setSubmitting(true)
    try {
      await routineApi.createFromSession({
        session_id: sessionId.trim(),
        name: name.trim(),
      })
      toast.success('例程创建成功(可在卡片中查看蒸馏出的模板与槽位)')
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '创建失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[480px]">
        <DialogHeader>
          <DialogTitle>从会话创建例程</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <div className="space-y-1.5">
            <Label>来源会话ID</Label>
            <Input
              value={sessionId}
              onChange={(e) => setSessionId(e.target.value)}
              placeholder="从会话详情页地址栏复制(sessions/后的一串字符)"
              maxLength={64}
            />
            <p className="text-xs text-muted-foreground">
              系统读取该会话的成功轨迹, 自动泛化为参数化任务模板(易变值抽为槽位)
            </p>
          </div>
          <div className="space-y-1.5">
            <Label>例程名称</Label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="如: 出库数据日报"
              maxLength={50}
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting ? '蒸馏中...' : '创建'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
