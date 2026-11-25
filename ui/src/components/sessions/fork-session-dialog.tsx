'use client'

import { useState } from 'react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'

/** 续跑消息长度上限(与后端聊天输入的合理上限对齐,防误粘超长文本) */
const MAX_RESUME_MESSAGE_LENGTH = 2000

export type ForkSessionDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 确认分叉: 传入用户填写的续跑消息(空串=不续跑,新会话等待输入),返回是否成功 */
  onConfirm: (resumeMessage: string) => Promise<boolean>
}

/**
 * 分叉任务弹窗(S2轨迹回放与分叉)
 *
 * 从最后一轮用户消息之前分叉出新会话(复制之前的历史,丢弃最后一轮),
 * 用于失败任务重跑或同起点 A/B 对比;可选填写续跑消息立即后台执行。
 */
export function ForkSessionDialog({
  open,
  onOpenChange,
  onConfirm,
}: ForkSessionDialogProps) {
  const [resumeDraft, setResumeDraft] = useState('')
  const [forking, setForking] = useState(false)

  const handleConfirm = async () => {
    if (forking) return
    setForking(true)
    try {
      const ok = await onConfirm(resumeDraft.trim())
      if (ok) {
        setResumeDraft('')
        onOpenChange(false)
      }
    } finally {
      setForking(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle className="text-lg font-semibold">分叉任务</DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
            将复制最后一轮用户消息之前的全部对话历史生成新任务（最后一轮将被丢弃），
            可用于重跑失败的任务或换个思路再试一次；如需立即执行，填写下方续跑指令。
          </DialogDescription>
        </DialogHeader>
        <textarea
          value={resumeDraft}
          onChange={(e) => setResumeDraft(e.target.value)}
          maxLength={MAX_RESUME_MESSAGE_LENGTH}
          aria-label="续跑指令(可选)"
          placeholder="续跑指令（可选）：留空则新任务等待你输入，填写则分叉后立即执行"
          rows={3}
          className="bg-background border-input w-full resize-none rounded-md border px-3 py-2 text-sm outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/50"
        />
        <DialogFooter>
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => onOpenChange(false)}
            disabled={forking}
          >
            取消
          </Button>
          <Button className="cursor-pointer" onClick={handleConfirm} disabled={forking}>
            {forking ? '分叉中...' : '创建分叉任务'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
