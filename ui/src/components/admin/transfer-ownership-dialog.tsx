'use client'

import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Search } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { adminApi } from '@/lib/api'
import type { AdminUser } from '@/lib/api/types'

type Props = {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 被转移资产的展示文案(如 Bot「分析助手」) */
  assetLabel: string
  /** 执行转移, 成功后由调用方自行刷新列表 */
  onTransfer: (toUserId: string) => Promise<void>
}

/**
 * 资产所有权转移弹窗(仅超级管理员入口)
 *
 * 通过用户搜索选定接收人后确认转移; 仅修改属主, 配置/版本/凭证保持不变。
 * 接收人不能是当前属主(由后端校验并返回可读原因)。
 */
export function TransferOwnershipDialog({ open, onOpenChange, assetLabel, onTransfer }: Props) {
  const [keyword, setKeyword] = useState('')
  const [users, setUsers] = useState<AdminUser[]>([])
  const [loading, setLoading] = useState(false)
  const [target, setTarget] = useState<AdminUser | null>(null)
  const [submitting, setSubmitting] = useState(false)

  // 每次打开重置选择, 避免沿用上一次的接收人
  useEffect(() => {
    if (open) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- 弹窗打开时重置上一次的选择
      setKeyword('')
      setUsers([])
      setTarget(null)
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          setLoading(true)
          const data = await adminApi.listUsers({
            page: 1,
            page_size: 10,
            search: keyword.trim() || undefined,
          })
          setUsers(data.users || [])
        } catch (e) {
          toast.error(e instanceof Error ? e.message : '加载用户列表失败')
        } finally {
          setLoading(false)
        }
      })()
    }, 300)
    return () => window.clearTimeout(timer)
  }, [open, keyword])

  const handleConfirm = async () => {
    if (!target) {
      toast.error('请先选择接收人')
      return
    }
    setSubmitting(true)
    try {
      await onTransfer(target.user_id)
      toast.success(`已转移给 ${target.display_name || target.username}`)
      onOpenChange(false)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '转移失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !submitting && onOpenChange(next)}>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>转移所有权</DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            将 {assetLabel} 转移给其他用户。仅变更属主，配置、版本、授权与凭证保持不变。
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="pl-8"
              placeholder="搜索用户名/显示名/手机号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>

          <div className="max-h-56 overflow-y-auto rounded-md border">
            {loading ? (
              <p className="py-6 text-center text-xs text-muted-foreground">加载中...</p>
            ) : users.length === 0 ? (
              <p className="py-6 text-center text-xs text-muted-foreground">未匹配到用户</p>
            ) : (
              <ul className="divide-y">
                {users.map((user) => {
                  const active = target?.user_id === user.user_id
                  return (
                    <li key={user.user_id}>
                      <button
                        type="button"
                        onClick={() => setTarget(user)}
                        className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm transition-colors cursor-pointer ${
                          active ? 'bg-primary/10 text-primary' : 'hover:bg-muted'
                        }`}
                      >
                        <span className="min-w-0">
                          <span className="block truncate font-medium">
                            {user.display_name || user.username}
                          </span>
                          <span className="block truncate text-xs text-muted-foreground">
                            {user.username}{user.phone ? ` · ${user.phone}` : ''}
                          </span>
                        </span>
                        {!user.is_active && (
                          <span className="shrink-0 text-xs text-destructive">已禁用</span>
                        )}
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={submitting}>
            取消
          </Button>
          <Button onClick={() => void handleConfirm()} disabled={submitting || !target}>
            {submitting ? '转移中...' : '确认转移'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
