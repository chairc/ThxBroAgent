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

import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { toast } from 'sonner'
import { Check, X } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { playContentEnter } from '@/lib/ui/motion-transition'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import type { AdminSkillReviewItem, AdminSkillReviewListData } from '@/lib/api/types'

/** 技能审核每页数量(4 列 × 4 行) */
const PAGE_SIZE = 16

type ReviewStatus = 'pending' | 'approved' | 'rejected'

const STATUS_TABS: { value: ReviewStatus; labelKey: MessageKey; hintKey: MessageKey }[] = [
  {
    value: 'pending',
    labelKey: 'admin.skills.review.tab.pending.label',
    hintKey: 'admin.skills.review.tab.pending.hint',
  },
  {
    value: 'approved',
    labelKey: 'admin.skills.review.tab.approved.label',
    hintKey: 'admin.skills.review.tab.approved.hint',
  },
  {
    value: 'rejected',
    labelKey: 'admin.skills.review.tab.rejected.label',
    hintKey: 'admin.skills.review.tab.rejected.hint',
  },
]

const REVIEW_STATUS_LABEL_KEYS: Record<string, MessageKey> = {
  pending: 'admin.skills.review.status.pending',
  approved: 'admin.skills.review.status.approved',
  rejected: 'admin.skills.review.status.rejected',
}

/** 审核状态徽标配色: 待审核黄色, 已通过绿色, 已驳回红色 */
const REVIEW_STATUS_TONES: Record<string, string> = {
  pending: 'bg-warning-500/10 text-warning-600',
  approved: 'bg-success-500/10 text-success-600',
  rejected: 'bg-destructive/10 text-destructive',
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
  const { t } = useI18n()
  const { can } = useAuth()
  const canRead = can('admin.content.review.read')
  const canWrite = can('admin.content.review.write')
  const { enabled: motionEnabled } = useMotion()
  /** 列表内容容器: 状态切换时播放入场过渡 */
  const contentRef = useRef<HTMLDivElement>(null)
  /** 上一次审核状态: 首次挂载不播放 */
  const previousStatusRef = useRef<ReviewStatus>('pending')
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
    if (!canRead) {
      setLoading(false)
      return
    }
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
      setError(e instanceof Error ? e.message : t('admin.skills.review.toast.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canRead, status, t])

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 审核状态切换时拉取对应队列
    void load(1)
  }, [canRead, load])

  // 状态切换动效: 与后台其他子视图共用同一入场过渡, 保持管理台动效一致
  useEffect(() => {
    if (previousStatusRef.current === status) return
    previousStatusRef.current = status
    if (!motionEnabled) return
    playContentEnter(contentRef.current)
  }, [status, motionEnabled])

  const { refreshing, refresh } = useRefresh(useCallback(() => load(page), [load, page]))

  const handleApprove = async (item: AdminSkillReviewItem) => {
    if (!canWrite) return
    setBusyId(item.skill_id)
    try {
      await adminApi.approveSkillReview(item.skill_id)
      toast.success(t('admin.skills.review.toast.approved', { name: item.name }))
      await load(page)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.review.toast.approveFailed'))
    } finally {
      setBusyId(null)
    }
  }

  const openReject = (item: AdminSkillReviewItem) => {
    setRejectTarget(item)
    setRejectReason('')
  }

  const handleReject = async () => {
    if (!rejectTarget || !canWrite) return
    if (!rejectReason.trim()) {
      toast.error(t('admin.skills.review.toast.reasonRequired'))
      return
    }
    setRejecting(true)
    try {
      await adminApi.rejectSkillReview(rejectTarget.skill_id, rejectReason.trim())
      toast.success(t('admin.skills.review.toast.rejected', { name: rejectTarget.name }))
      setRejectTarget(null)
      await load(page)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('admin.skills.review.toast.rejectFailed'))
    } finally {
      setRejecting(false)
    }
  }

  const statusTabs = useMemo(
    () =>
      STATUS_TABS.map((tab) => ({
        value: tab.value,
        label: t(tab.labelKey),
        hint: t(tab.hintKey),
      })),
    [t],
  )
  const activeTab = statusTabs.find((tab) => tab.value === status) ?? statusTabs[0]
  const reviewStatusLabel = (value: string) => {
    const key = REVIEW_STATUS_LABEL_KEYS[value]
    return key ? t(key) : value
  }
  const items = data?.skills ?? []
  const total = data?.total ?? 0
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  if (!canRead) {
    return (
      <div className="flex min-h-0 flex-1 flex-col gap-4">
        <p className="py-10 text-center text-sm text-muted-foreground">
          {t('admin.skills.review.noReadPermission')}
        </p>
      </div>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {statusTabs.map((tab) => (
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
        <Button variant="outline" size="icon" onClick={() => void refresh()} disabled={loading || refreshing}>
          <RefreshIcon spinning={refreshing} className="h-4 w-4" />
        </Button>
      </div>

      <div ref={contentRef} className="flex min-h-0 flex-1 flex-col gap-4">
      <p className="text-xs text-muted-foreground">{activeTab.hint}</p>
      {!canWrite && (
        <p className="text-xs text-muted-foreground">{t('admin.skills.review.readonlyHint')}</p>
      )}

      {/* 卡片网格区: 仅此区域滚动, 分页固定在底部 */}
      <RefreshableContent
        refreshing={refreshing && data !== null}
        className="min-h-0 flex-1"
        contentClassName="h-full overflow-y-auto pb-1 pr-1"
      >
        {loading && !data ? (
          <p className="py-12 text-center text-sm text-muted-foreground">{t('common.loading')}</p>
        ) : error ? (
          <div className={cn('flex flex-col items-center gap-2 py-12 text-sm text-destructive', motionEnabled && 'motion-fade-up')}>
            <p>{error}</p>
            <Button variant="outline" size="sm" onClick={() => void load(page)}>{t('common.retry')}</Button>
          </div>
        ) : items.length === 0 ? (
          <p className={cn('py-12 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
            {status === 'pending'
              ? t('admin.skills.review.empty.pending')
              : t('admin.skills.review.empty.records', { label: activeTab.label })}
          </p>
        ) : (
          <div className={cn('grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4', motionEnabled && 'motion-fade-up')}>
            {items.map((item, index) => (
              <div
                key={item.skill_id}
                className={cn('flex flex-col rounded-lg border bg-card p-4', motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                {/* 状态徽标固定在行首, 与技能名同处一行, 超长省略 */}
                <div className="flex min-w-0 items-center gap-2">
                  <Badge
                    variant="outline"
                    className={`shrink-0 ${REVIEW_STATUS_TONES[item.review_status] ?? ''}`}
                  >
                    {reviewStatusLabel(item.review_status)}
                  </Badge>
                  <span className="min-w-0 truncate font-mono text-sm font-medium" title={item.name}>
                    {item.name}
                  </span>
                </div>
                {/* 描述最多两行, 悬停查看全文 */}
                <p
                  className="mt-2 line-clamp-2 text-xs text-muted-foreground"
                  title={item.description || t('admin.skills.common.noDescription')}
                >
                  {item.description || t('admin.skills.common.noDescription')}
                </p>
                {item.review_reason && (
                  <p
                    className={`mt-1 line-clamp-2 text-xs ${item.review_status === 'rejected' ? 'text-destructive' : 'text-muted-foreground'}`}
                    title={item.review_reason}
                  >
                    {t('admin.skills.review.reason', { reason: item.review_reason })}
                  </p>
                )}
                {/* 属主/提交时间固定在卡片底部, 不受描述长度影响 */}
                <div className="mt-auto space-y-2 pt-3">
                  {item.review_status === 'pending' && canWrite && (
                    <div className="flex justify-end gap-2">
                      <Button
                        size="sm"
                        className="cursor-pointer"
                        disabled={busyId === item.skill_id}
                        onClick={() => void handleApprove(item)}
                      >
                        <Check className="mr-1 h-3.5 w-3.5" />
                        {t('admin.skills.review.action.approve')}
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        className="cursor-pointer"
                        disabled={busyId === item.skill_id}
                        onClick={() => openReject(item)}
                      >
                        <X className="mr-1 h-3.5 w-3.5" />
                        {t('admin.skills.review.action.reject')}
                      </Button>
                    </div>
                  )}
                  <p className="text-xs text-muted-foreground">
                    {t('admin.skills.review.owner', {
                      owner: item.owner_user_id ? item.owner_user_id.slice(0, 8) : t('admin.skills.common.none'),
                      time: item.submitted_at ? formatTime(item.submitted_at) : t('admin.skills.common.none'),
                    })}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </RefreshableContent>

      {totalPages > 1 && (
        <nav
          aria-label={t('admin.skills.review.paginationAria')}
          className="flex shrink-0 items-center justify-center gap-3 border-t pt-3"
        >
          <Button
            variant="outline"
            size="sm"
            disabled={loading || page <= 1}
            onClick={() => void load(Math.max(1, page - 1))}
          >
            {t('admin.skills.pagination.prev')}
          </Button>
          <span className="text-sm text-muted-foreground">
            {t('admin.skills.pagination.page', { page, totalPages, total })}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={loading || page >= totalPages}
            onClick={() => void load(Math.min(totalPages, page + 1))}
          >
            {t('admin.skills.pagination.next')}
          </Button>
        </nav>
      )}
      </div>

      <Dialog open={rejectTarget !== null} onOpenChange={(open) => !open && setRejectTarget(null)}>
        <DialogContent className="sm:max-w-[480px]">
          <DialogHeader>
            <DialogTitle>{t('admin.skills.review.reject.title', { name: rejectTarget?.name ?? '' })}</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground">
              {t('admin.skills.review.reject.description')}
            </DialogDescription>
          </DialogHeader>
          <Input
            value={rejectReason}
            maxLength={500}
            onChange={(event) => setRejectReason(event.target.value)}
            placeholder={t('admin.skills.review.reject.placeholder')}
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setRejectTarget(null)} disabled={rejecting}>
              {t('common.cancel')}
            </Button>
            <Button
              variant="destructive"
              onClick={() => void handleReject()}
              disabled={rejecting || !rejectReason.trim()}
            >
              {rejecting ? t('admin.skills.review.reject.submitting') : t('admin.skills.review.reject.confirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
