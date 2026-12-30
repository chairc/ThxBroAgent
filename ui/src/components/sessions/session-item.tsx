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

import {useCallback} from 'react'
import {Loader2, MessageCircle} from 'lucide-react'
import {HoverScrollText} from '@/components/ui/hover-scroll-text'
import {Item, ItemContent, ItemMedia} from '@/components/ui/item'
import {Avatar, AvatarGroupCount} from '@/components/ui/avatar'
import {SessionItemActions} from '@/components/sessions/session-item-actions'
import {useUiFeatures} from '@/hooks/use-ui-features'
import {useI18n} from '@/i18n/provider'
import {TASK_TYPE_CONFIG, taskTypeLabel} from '@/lib/labels/task-type'
import {sessionRunLabel, deriveSessionRunState} from '@/lib/labels/session-status'
import type {Project, Session} from '@/lib/api'

type SessionItemProps = {
  session: Session
  isActive: boolean
  onClick: (sessionId: string) => void
  onDelete: (session: Session) => void
  /** 是否为任务合并条目(展示任务标记) */
  isTaskMerged?: boolean
  /** 后台完成且尚未查看(左栏圆点); 进入会话后由 Provider 清除 */
  unseen?: boolean
  /** 任务类型: scheduled=定时任务, template=模板任务(仅 isTaskMerged=true 时生效) */
  taskType?: string
  /** 合并的会话数(仅 isTaskMerged=true 时展示) */
  taskSessionCount?: number
  /** 可移入的项目列表(用于「移入项目」子菜单) */
  projects?: Project[]
  /** 移入/移出项目回调(projectId为null表示移出项目) */
  onMoveToProject?: (sessionId: string, projectId: string | null) => void
  /** 重命名回调(缺省则不展示「重命名」菜单项, 如定时任务合并条目) */
  onRename?: (session: Session) => void
}

/**
 * 单个会话列表项
 * 展示会话标题、描述、时间及操作菜单
 * 支持任务合并展示: isTaskMerged=true 时根据taskType显示对应图标与标签
 */
export function SessionItem({
  session,
  isActive,
  onClick,
  onDelete,
  isTaskMerged = false,
  unseen = false,
  taskType,
  taskSessionCount,
  projects,
  onMoveToProject,
  onRename,
}: SessionItemProps) {
  const uiFeatures = useUiFeatures()
  const {t} = useI18n()

  const handleClick = useCallback(() => {
    onClick(session.session_id)
  }, [onClick, session.session_id])

  // 三态口径: pending/running=执行中, waiting=等待你, completed=已完成
  const runState = deriveSessionRunState(session.status)
  const isRunning = runState === 'running'
  // 后台完成信号: 由 Provider 的「完成未查看」集合驱动, 当前会话不显示
  const showUnreadDot = uiFeatures.background_completion_notify && !isActive && unseen
  // 三态徽标: 与未读圆点共用开关, idle 不渲染
  const showStateBadge = uiFeatures.background_completion_notify && runState !== 'idle'

  // 任务类型配置: 默认scheduled(向后兼容无taskType的历史数据)
  const taskConfig = isTaskMerged
    ? TASK_TYPE_CONFIG[taskType || 'scheduled'] || TASK_TYPE_CONFIG.scheduled
    : null
  const TaskIcon = taskConfig?.icon

  return (
    <Item
      className={`px-2 py-1 hover:bg-sidebar-accent cursor-pointer gap-2 items-center ${isActive ? 'bg-sidebar-accent' : ''}`}
      onClick={handleClick}
    >
      {/* 左侧图标: 与中间标题行等高, 任务条目用对应类型图标, 普通会话用圆形对话气泡 */}
      <ItemMedia>
        <Avatar className="size-5">
          <AvatarGroupCount className="size-full [&>svg]:size-3">
            {isRunning
              ? <Loader2 className="animate-spin"/>
              : TaskIcon
                ? <TaskIcon/>
                : <MessageCircle/>
            }
          </AvatarGroupCount>
        </Avatar>
      </ItemMedia>
      {/* 中间内容: 仅展示标题(不再展示回复内容) */}
      <ItemContent className="gap-0 min-w-0">
        <div className="flex items-center gap-1.5 min-w-0">
          <HoverScrollText
            text={session.title || t('sessions.untitled')}
            className="text-sm font-medium flex-1 min-w-0"
          />
          {showStateBadge && (
            <span
              data-testid="session-state-badge"
              className={`shrink-0 rounded px-1 py-0.5 text-xs leading-none ${
                runState === 'running'
                  ? 'bg-info-50 text-info-600 dark:bg-info-950/40 dark:text-info-400'
                  : runState === 'waiting'
                    ? 'bg-warning-50 text-warning-600 dark:bg-warning-950/40 dark:text-warning-400'
                    : 'bg-muted text-muted-foreground'
              }`}
            >
              {sessionRunLabel(runState)}
            </span>
          )}
          {showUnreadDot && (
            <span
              data-testid="session-unread-dot"
              title={t('sessions.item.unreadDot')}
              className="size-1.5 shrink-0 rounded-full bg-primary"
            />
          )}
          {isTaskMerged && taskConfig && TaskIcon && (
            <span className="flex items-center gap-0.5 text-xs px-1 py-0.5 rounded bg-success-50 dark:bg-success-950/40 text-success-600 dark:text-success-400 flex-shrink-0">
              <TaskIcon className="h-2.5 w-2.5"/>
              {taskSessionCount && taskSessionCount > 1
                ? t('sessions.item.taskCount', {count: taskSessionCount})
                : taskTypeLabel(taskType)}
            </span>
          )}
        </div>
      </ItemContent>
      {/* 右侧: 日期常显; 悬停(或菜单展开)时日期淡出并显示三点操作按钮 */}
      <SessionItemActions
        session={session}
        onDelete={onDelete}
        projects={projects}
        onMoveToProject={onMoveToProject}
        onRename={onRename}
      />
    </Item>
  )
}
