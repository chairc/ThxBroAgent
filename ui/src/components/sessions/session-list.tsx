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

import {useCallback, useEffect, useMemo, useRef, useState} from 'react'
import {useParams, useRouter} from 'next/navigation'
import {toast} from 'sonner'
import {CircleAlert, RefreshCw} from 'lucide-react'
import {Button} from '@/components/ui/button'
import {ItemGroup} from '@/components/ui/item'
import {SessionItem} from '@/components/sessions/session-item'
import {DeleteSessionDialog} from '@/components/sessions/delete-session-dialog'
import {RenameSessionDialog} from '@/components/sessions/rename-session-dialog'
import {TaskSessionHistory} from '@/components/automation/task-session-history'
import {useSessions} from '@/hooks/use-sessions'
import {useProjects} from '@/providers/projects-provider'
import {useI18n} from '@/i18n/provider'
import type {Session} from '@/lib/api'

/** 每批渲染的条目数: 触底后追加一批, 避免任务过多时一次性挂载全部 DOM */
const RENDER_BATCH_SIZE = 30

/** 向上查找最近的可滚动祖先, 作为 IntersectionObserver 的 root(使预载边距相对滚动容器生效) */
function findScrollRoot(el: HTMLElement | null): HTMLElement | null {
  let node = el?.parentElement ?? null
  while (node) {
    const overflowY = getComputedStyle(node).overflowY
    if (overflowY === 'auto' || overflowY === 'scroll') return node
    node = node.parentElement
  }
  return null
}

/** 合并后的列表条目: 普通会话或定时任务合并条目 */
type MergedItem = {
  /** 条目类型: session=普通会话, task=定时/模板任务合并条目 */
  type: 'session' | 'task'
  /** 任务id(仅 type=task 时有值) */
  taskId?: string
  /** 任务类型: scheduled=定时任务, template=模板任务(仅 type=task 时有值) */
  taskType?: string
  /** 会话对象(普通条目=自身, 合并条目=最新一条会话) */
  session: Session
  /** 合并的会话数(仅 type=task 时有值) */
  sessionCount?: number
}

/** 删除目标: 单条会话或定时任务批量删除 */
type DeleteTarget =
  | { type: 'session'; session: Session }
  | { type: 'task'; taskId: string; taskName: string }

/**
 * 将会话列表按 automation_task_id 合并: 同一任务的会话合并为一条, 无 automation_task_id 的独立展示。
 * 合并条目取最新会话(latest_message_at 最大)的数据, 未读数累加。
 * 所有条目按 latest_message_at 倒序排列。
 */
function mergeSessions(sessions: Session[]): MergedItem[] {
  const taskGroups = new Map<string, Session[]>()
  const standalone: Session[] = []

  for (const s of sessions) {
    if (s.automation_task_id) {
      const group = taskGroups.get(s.automation_task_id) || []
      group.push(s)
      taskGroups.set(s.automation_task_id, group)
    } else {
      standalone.push(s)
    }
  }

  const items: MergedItem[] = []

  // 普通会话 → 独立条目
  for (const s of standalone) {
    items.push({type: 'session', session: s})
  }

  // 定时/模板任务会话 → 合并条目
  for (const [taskId, group] of taskGroups) {
    // 按 latest_message_at 倒序, 取最新会话作为展示数据
    const sorted = [...group].sort((a, b) => {
      const ta = a.latest_message_at ? new Date(a.latest_message_at).getTime() : 0
      const tb = b.latest_message_at ? new Date(b.latest_message_at).getTime() : 0
      return tb - ta
    })
    const latest = sorted[0]
    const totalUnread = group.reduce((sum, s) => sum + (s.unread_message_count || 0), 0)
    items.push({
      type: 'task',
      taskId,
      taskType: latest.automation_task_type || 'scheduled',
      session: {...latest, unread_message_count: totalUnread},
      sessionCount: group.length,
    })
  }

  // 所有条目按 latest_message_at 倒序
  return items.sort((a, b) => {
    const ta = a.session.latest_message_at ? new Date(a.session.latest_message_at).getTime() : 0
    const tb = b.session.latest_message_at ? new Date(b.session.latest_message_at).getTime() : 0
    return tb - ta
  })
}

/**
 * 会话列表组件
 * 负责渲染列表(支持定时任务合并展示)、处理路由导航、删除操作及任务执行历史视图切换。
 *
 * 交互流程:
 *  - 普通会话: 点击 → 跳转会话详情
 *  - 定时任务合并条目: 点击 → 切换到执行历史视图(含返回按钮)
 *  - 执行历史视图: 点击记录 → 跳转对应会话详情; 点击返回 → 回到会话列表
 */
export function SessionList() {
  const router = useRouter()
  const params = useParams()
  const {t} = useI18n()
  const {sessions, loading, error, refresh, deleteSession, renameSession, deleteSessionsByTaskId, unseenSessionIds} = useSessions()
  const {activeProjectId, projects, moveSession} = useProjects()

  const [pendingDelete, setPendingDelete] = useState<DeleteTarget | null>(null)
  // 重命名目标: null=未打开; original 保留原标题, 用于「未改动不允许提交」的判定
  const [renaming, setRenaming] = useState<{sessionId: string; original: string; draft: string} | null>(null)
  // 执行历史视图状态: null=列表视图, {taskId, taskName}=历史视图
  const [historyView, setHistoryView] = useState<{taskId: string; taskName: string} | null>(null)

  // 合并会话列表(按选中项目过滤: 未选中项目时展示全部)
  const mergedItems = useMemo(() => {
    const visible = activeProjectId
      ? sessions.filter((s) => s.project_id === activeProjectId)
      : sessions
    return mergeSessions(visible)
  }, [sessions, activeProjectId])

  // ---------- 触底懒加载(增量渲染) ----------
  // 会话数据本就由 Provider 全量持有, 此处只控制"挂载到 DOM 的条目数":
  // 首屏仅渲染一批, 滚动到接近底部时再追加一批, 降低任务量大时的首屏渲染延迟。
  const [renderLimit, setRenderLimit] = useState(RENDER_BATCH_SIZE)
  const sentinelRef = useRef<HTMLDivElement>(null)
  const visibleItems = mergedItems.slice(0, renderLimit)
  const hasMore = renderLimit < mergedItems.length

  useEffect(() => {
    const sentinel = sentinelRef.current
    if (!sentinel || !hasMore) return

    const observer = new IntersectionObserver(
      (entries) => {
        // observe() 时会立即回调一次当前相交状态, 故首屏未填满会自动连续追加直到填满或到底;
        // 每次追加后 renderLimit 变化会重建 observer(下轮依赖), 从而对"仍在视口内"继续加载
        if (entries.some((e) => e.isIntersecting)) {
          setRenderLimit((limit) => limit + RENDER_BATCH_SIZE)
        }
      },
      {root: findScrollRoot(sentinel), rootMargin: '200px'},
    )
    observer.observe(sentinel)
    return () => observer.disconnect()
  }, [hasMore, renderLimit])

  // 当前路由的会话id, 用于判断高亮状态
  const currentSessionId = String(params?.id ?? '')
  // 当前会话所属的自动化任务id(若当前查看的会话属于某任务, 合并条目需高亮)
  const currentTaskId = sessions.find((s) => s.session_id === currentSessionId)?.automation_task_id

  const handleSessionClick = useCallback((sessionId: string) => {
    router.push(`/sessions/${sessionId}`)
  }, [router])

  // 单条会话删除请求
  const handleDeleteRequest = useCallback((session: Session) => {
    setPendingDelete({type: 'session', session})
  }, [])

  // 重命名请求: 以原标题初始化草稿
  // (在打开事件里初始化, 弹窗组件就不需要 effect 去同步初值, 也避免残留上次输入)
  const handleRenameRequest = useCallback((session: Session) => {
    const original = session.title || ''
    setRenaming({sessionId: session.session_id, original, draft: original})
  }, [])

  const handleRenameConfirm = useCallback(async () => {
    if (!renaming) return
    const nextTitle = renaming.draft.trim()
    const success = await renameSession(renaming.sessionId, nextTitle)
    if (success) {
      toast.success(t('sessions.rename.success', { title: nextTitle }))
    } else {
      toast.error(t('sessions.rename.failed'))
    }
    setRenaming(null)
  }, [renaming, renameSession, t])

  // 定时任务合并条目删除请求(批量删除该任务下所有会话)
  const handleTaskDeleteRequest = useCallback((taskId: string, taskName: string) => {
    setPendingDelete({type: 'task', taskId, taskName})
  }, [])

  const handleDeleteConfirm = useCallback(async () => {
    if (!pendingDelete) return

    if (pendingDelete.type === 'session') {
      // 单条会话删除
      const sessionTitle = pendingDelete.session.title || t('sessions.untitled')
      const success = await deleteSession(pendingDelete.session.session_id)
      if (success) {
        toast.success(t('sessions.delete.success', { title: sessionTitle }))
        if (params?.id === pendingDelete.session.session_id) {
          router.push('/')
        }
      } else {
        toast.error(t('sessions.delete.failed', { title: sessionTitle }))
      }
    } else {
      // 定时任务批量删除
      const taskName = pendingDelete.taskName || t('sessions.scheduled.defaultName')
      const success = await deleteSessionsByTaskId(pendingDelete.taskId)
      if (success) {
        toast.success(t('sessions.taskDelete.success', { name: taskName }))
        // 如果当前查看的会话属于该任务, 跳转到首页
        if (currentTaskId === pendingDelete.taskId) {
          router.push('/')
        }
      } else {
        toast.error(t('sessions.taskDelete.failed', { name: taskName }))
      }
    }

    setPendingDelete(null)
  }, [pendingDelete, deleteSession, deleteSessionsByTaskId, params?.id, router, currentTaskId, t])

  const handleDialogOpenChange = useCallback((open: boolean) => {
    if (!open) {
      setPendingDelete(null)
    }
  }, [])

  // 移入/移出项目: 调整会话归属, 成功后由Provider触发会话列表刷新
  const handleMoveToProject = useCallback(
    async (sessionId: string, projectId: string | null) => {
      const success = await moveSession(sessionId, projectId)
      if (success) {
        const projectName = projects.find((p) => p.project_id === projectId)?.name ?? ''
        toast.success(
          projectId
            ? t('sessions.move.success', { name: projectName })
            : t('sessions.move.removed'),
        )
      } else {
        toast.error(t('sessions.move.failed'))
      }
    },
    [moveSession, projects, t]
  )

  // 执行历史视图: 展示任务执行记录 + 返回按钮
  if (historyView) {
    return (
      <TaskSessionHistory
        taskId={historyView.taskId}
        taskName={historyView.taskName}
        onBack={() => setHistoryView(null)}
      />
    )
  }

  // 加载态：骨架屏
  if (loading) {
    return (
      <ItemGroup className="gap-1">
        {Array.from({length: 3}).map((_, i) => (
          <div
            key={i}
            className="flex items-center gap-2 p-2 animate-pulse"
          >
            <div className="size-8 rounded-full bg-muted"/>
            <div className="flex-1 space-y-1.5">
              <div className="h-3.5 bg-muted rounded w-3/4"/>
              <div className="h-3 bg-muted rounded w-1/2"/>
            </div>
          </div>
        ))}
      </ItemGroup>
    )
  }

  // 错误态
  if (error) {
    return (
      <div
        role="alert"
        className="flex flex-col items-center gap-3 px-4 py-8 text-center"
      >
        <span className="flex size-9 items-center justify-center rounded-full bg-background text-muted-foreground shadow-sm">
          <CircleAlert className="size-4" />
        </span>
        <div className="space-y-1">
          <p className="text-sm font-medium text-foreground">{t('sessions.loadFailed')}</p>
          <p className="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
            {error || t('errors.network')}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={refresh} className="gap-1.5">
          <RefreshCw className="size-3.5" />
          {t('common.retry')}
        </Button>
      </div>
    )
  }

  // 空态
  if (mergedItems.length === 0) {
    return (
      <div className="py-8 text-center text-sm text-muted-foreground">
        {activeProjectId ? t('sessions.empty.project') : t('sessions.empty')}
      </div>
    )
  }

  return (
    <>
      <ItemGroup className="gap-1">
        {visibleItems.map((item) => {
          // 任务合并条目: 点击切换到执行历史视图
          // 普通会话: 点击跳转会话详情
          const handleClick = item.type === 'task'
            ? () => setHistoryView({taskId: item.taskId!, taskName: item.session.title})
            : handleSessionClick

          // 高亮判断: 任务条目高亮当当前会话属于该任务; 普通条目高亮当session_id匹配
          const isActive = item.type === 'task'
            ? currentTaskId === item.taskId
            : item.session.session_id === currentSessionId

          // 删除回调: 任务条目走批量删除, 普通条目走单条删除
          const handleDelete = item.type === 'task'
            ? () => handleTaskDeleteRequest(item.taskId!, item.session.title)
            : () => handleDeleteRequest(item.session)

          return (
            <SessionItem
              key={item.type === 'task' ? `task-${item.taskId}` : item.session.session_id}
              session={item.session}
              isActive={isActive}
              onClick={handleClick}
              onDelete={handleDelete}
              isTaskMerged={item.type === 'task'}
              // 任务合并条目代表多条会话, 不参与单会话的未读圆点
              unseen={item.type !== 'task' && unseenSessionIds.includes(item.session.session_id)}
              taskType={item.taskType}
              taskSessionCount={item.sessionCount}
              projects={projects}
              onMoveToProject={handleMoveToProject}
              // 重命名只对单条普通会话开放: 合并条目代表整个定时任务,
              // 其展示标题由任务名驱动, 单独重命名其中一条会话会与任务名不一致
              onRename={item.type === 'task' ? undefined : handleRenameRequest}
            />
          )
        })}
      </ItemGroup>

      {/* 触底哨兵: 仅在还有未渲染条目时挂载, 进入视口即追加一批 */}
      {hasMore && <div ref={sentinelRef} className="h-4 shrink-0" aria-hidden/>}

      {/* 删除确认弹窗 */}
      <DeleteSessionDialog
        open={!!pendingDelete}
        onOpenChange={handleDialogOpenChange}
        onConfirm={handleDeleteConfirm}
        title={pendingDelete?.type === 'task' ? t('sessions.taskDelete.title') : undefined}
        description={pendingDelete?.type === 'task'
          ? t('sessions.taskDelete.description')
          : undefined
        }
      />

      {/* 重命名弹窗 */}
      <RenameSessionDialog
        open={!!renaming}
        onOpenChange={(open) => {
          if (!open) setRenaming(null)
        }}
        value={renaming?.draft ?? ''}
        onValueChange={(draft) => setRenaming((prev) => (prev ? {...prev, draft} : prev))}
        canSubmit={!!renaming
          && renaming.draft.trim().length > 0
          && renaming.draft.trim() !== renaming.original}
        onConfirm={handleRenameConfirm}
      />
    </>
  )
}
