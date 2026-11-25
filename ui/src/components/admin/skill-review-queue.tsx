'use client'

import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Check, RefreshCw, X } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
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
import type { AdminSkillReviewItem, AdminSkillReviewListData } from '@/lib/api/types'

const PAGE_SIZE = 20

type ReviewStatus = 'pending' | 'approved' | 'rejected'

const STATUS_TABS: { value: ReviewStatus; label: string; hint: string }[] = [
  { value: 'pending', label: '待审核', hint: '属主提交转公开，通过后其他人才可见' },
  { value: 'approved', label: '已通过', hint: '已转为公开技能' },
  { value: 'rejected', label: '已驳回', hint: '已回退为个人技能，驳回原因会转达作者' },
]

const REVIEW_STATUS_LABELS: Record<string, string> = {
  pending: '待审核',
  approved: '已通过',
  rejected: '已驳回',
}

function formatTime(value: string | null): string {
  return value ? new Date(value).toLocaleString('zh-CN') : '—'
}

/**
 * 管理端「公开技能审核队列」
 *
 * 属主提交个人技能转公开后进入 pending; 管理员可在此通过(公开可见)
 * 或驳回(必填原因, 技能回退为个人技能)。审核通过/驳回都会同步当前版本状态。
 */
export function SkillReviewQueue() {
  const [status, setStatus] = useState<ReviewStatus>('pending')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<AdminSkillReviewListData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  /** 正在处理的技能(禁用按钮防重复提交) */
  const [busyId, setBusyId] = useState<string | null>(null)
  const [rejectTarget, setRejectTarget] = useState<AdminSkillReviewItem | null>(null)
  const [rejectReason, setRejectReason] = useState('')
  const [rejecting, setRejecting] = useState(false)

  const load = useCallback(async (nextPage: number) => {
    setLoading(true)
    setError(null)
    try {
      const result = await adminApi.listSkillReviews({
        review_status: status,
        page: nextPage,
        page_size: PAGE_SIZE,
      })
      setData(result)
      setPage(nextPage)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载审核队列失败')
    } finally {
      setLoading(false)
    }
  }, [status])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 审核状态切换时拉取对应队列
    void load(1)
  }, [load])

  const handleApprove = async (item: AdminSkillReviewItem) => {
    setBusyId(item.skill_id)
    try {
      await adminApi.approveSkillReview(item.skill_id)
      toast.success(`「${item.name}」已通过审核，其他用户现在可见`)
      await load(page)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '审核通过失败')
    } finally {
      setBusyId(null)
    }
  }

  const openReject = (item: AdminSkillReviewItem) => {
    setRejectTarget(item)
    setRejectReason('')
  }

  const handleReject = async () => {
    if (!rejectTarget) return
    if (!rejectReason.trim()) {
      toast.error('驳回必须填写原因，便于作者修改后重新提交')
      return
    }
    setRejecting(true)
    try {
      await adminApi.rejectSkillReview(rejectTarget.skill_id, rejectReason.trim())
      toast.success(`已驳回「${rejectTarget.name}」，原因已记录并转达作者`)
      setRejectTarget(null)
      await load(page)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '驳回失败')
    } finally {
      setRejecting(false)
    }
  }

  const activeTab = STATUS_TABS.find((tab) => tab.value === status) ?? STATUS_TABS[0]
  const items = data?.skills ?? []
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {STATUS_TABS.map((tab) => (
            <Button
              key={tab.value}
              variant={status === tab.value ? 'secondary' : 'ghost'}
              size="sm"
              onClick={() => setStatus(tab.value)}
            >
              {tab.label}
            </Button>
          ))}
        </div>
        <Button variant="outline" size="icon" onClick={() => void load(page)} disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
        </Button>
      </div>

      <p className="text-xs text-muted-foreground">{activeTab.hint}</p>

      {loading ? (
        <p className="py-12 text-center text-sm text-muted-foreground">加载中...</p>
      ) : error ? (
        <div className="flex flex-col items-center gap-2 py-12 text-sm text-destructive">
          <p>{error}</p>
          <Button variant="outline" size="sm" onClick={() => void load(page)}>重试</Button>
        </div>
      ) : items.length === 0 ? (
        <p className="py-12 text-center text-sm text-muted-foreground">
          {status === 'pending' ? '暂无待审核技能' : `暂无${activeTab.label}记录`}
        </p>
      ) : (
        <div className="space-y-2">
          {items.map((item) => (
            <div key={item.skill_id} className="rounded-lg border bg-card p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate font-mono text-sm font-medium">{item.name}</span>
                    <Badge variant={item.review_status === 'pending' ? 'secondary' : 'outline'}>
                      {REVIEW_STATUS_LABELS[item.review_status] || item.review_status}
                    </Badge>
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                    {item.description || '（无描述）'}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    属主 {item.owner_user_id.slice(0, 8)} · 提交于 {formatTime(item.submitted_at)}
                  </p>
                  {item.review_reason && (
                    <p className={`mt-1 text-xs ${item.review_status === 'rejected' ? 'text-destructive' : 'text-muted-foreground'}`}>
                      审核说明: {item.review_reason}
                    </p>
                  )}
                </div>
                {item.review_status === 'pending' && (
                  <div className="flex shrink-0 gap-2">
                    <Button
                      size="sm"
                      className="cursor-pointer"
                      disabled={busyId === item.skill_id}
                      onClick={() => void handleApprove(item)}
                    >
                      <Check className="mr-1 h-3.5 w-3.5" />
                      通过
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      className="cursor-pointer"
                      disabled={busyId === item.skill_id}
                      onClick={() => openReject(item)}
                    >
                      <X className="mr-1 h-3.5 w-3.5" />
                      驳回
                    </Button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {data && data.total > 0 && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>共 {data.total} 条 · 第 {data.page}/{totalPages} 页</span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page <= 1}
              onClick={() => void load(page - 1)}
            >
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={loading || page >= totalPages}
              onClick={() => void load(page + 1)}
            >
              下一页
            </Button>
          </div>
        </div>
      )}

      <Dialog open={rejectTarget !== null} onOpenChange={(open) => !open && setRejectTarget(null)}>
        <DialogContent className="sm:max-w-[480px]">
          <DialogHeader>
            <DialogTitle>驳回「{rejectTarget?.name}」</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground">
              驳回后技能回退为个人技能，原因会原样转达作者，建议说明需要修改的内容。
            </DialogDescription>
          </DialogHeader>
          <Input
            value={rejectReason}
            maxLength={500}
            onChange={(event) => setRejectReason(event.target.value)}
            placeholder="驳回原因（必填，例如：描述过于笼统，请补充适用场景与前置条件）"
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setRejectTarget(null)} disabled={rejecting}>
              取消
            </Button>
            <Button
              variant="destructive"
              onClick={() => void handleReject()}
              disabled={rejecting || !rejectReason.trim()}
            >
              {rejecting ? '提交中...' : '确认驳回'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
