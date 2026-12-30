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

/**
 * 会话条目右侧操作区
 *
 * 展示相对时间与省略号操作菜单(移入/移出项目、重命名、删除)。
 * 菜单项在 Portal 中渲染, React 合成事件仍会冒泡到条目 onClick(跳转),
 * 故触发按钮与各菜单项均显式阻止冒泡; 菜单展开期间淡出时间并锁定左侧悬停浮层。
 */

import {useCallback} from 'react'
import {Check, FolderInput, MoreHorizontal, Pencil, Trash} from 'lucide-react'
import {Button} from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {ItemActions} from '@/components/ui/item'
import {usePanelMenu} from '@/hooks/use-panel-menu'
import {useHydrated} from '@/hooks/use-hydrated'
import {useI18n} from '@/i18n/provider'
import {cn, formatRelativeDate} from '@/lib/utils'
import type {Project, Session} from '@/lib/api'

/** 会话条目右侧操作区属性 */
export type SessionItemActionsProps = {
  session: Session
  onDelete: (session: Session) => void
  /** 可移入的项目列表(用于「移入项目」子菜单) */
  projects?: Project[]
  /** 移入/移出项目回调(projectId为null表示移出项目, 缺省则不展示「移入项目」子菜单) */
  onMoveToProject?: (sessionId: string, projectId: string | null) => void
  /** 重命名回调(缺省则不展示「重命名」菜单项, 如定时任务合并条目) */
  onRename?: (session: Session) => void
}

/**
 * 会话条目右侧操作区
 *
 * Args:
 *   session: 会话对象
 *   onDelete: 删除回调
 *   projects: 可移入的项目列表
 *   onMoveToProject: 移入/移出项目回调
 *   onRename: 重命名回调
 *
 * Returns:
 *   ItemActions 区域节点: 相对时间与省略号操作菜单
 */
export function SessionItemActions({
  session,
  onDelete,
  projects,
  onMoveToProject,
  onRename,
}: SessionItemActionsProps) {
  // 水合标记: 由 useSyncExternalStore 驱动, 避免服务端渲染 Portal 菜单
  const mounted = useHydrated()
  // 省略号菜单(点击展开): 菜单打开期间锁定左侧悬停浮层, 避免面板收起
  const {open: menuOpen, setMenuOpen} = usePanelMenu()
  const {t} = useI18n()

  const dateLabel = formatRelativeDate(session.latest_message_at)
  const projectOptions = projects ?? []

  const handleDelete = useCallback((e: React.MouseEvent) => {
    e.stopPropagation()
    onDelete(session)
  }, [onDelete, session])

  // 移入/移出项目: 菜单项在Portal中渲染, 合成事件仍会冒泡到条目onClick(跳转), 需阻止冒泡
  const handleMove = useCallback((e: React.MouseEvent, projectId: string | null) => {
    e.stopPropagation()
    onMoveToProject?.(session.session_id, projectId)
  }, [onMoveToProject, session.session_id])

  // 重命名: 同移入项目, 菜单项点击需阻止冒泡, 避免触发条目跳转
  const handleRename = useCallback((e: React.MouseEvent) => {
    e.stopPropagation()
    onRename?.(session)
  }, [onRename, session])

  return (
    <ItemActions className="relative flex shrink-0 items-center gap-1 self-center">
      <span
        className={cn(
          'text-xs whitespace-nowrap text-muted-foreground transition-opacity',
          menuOpen ? 'opacity-0' : 'group-hover/item:opacity-0',
        )}
      >
        {dateLabel}
      </span>
      {mounted && (
        <DropdownMenu open={menuOpen} onOpenChange={setMenuOpen} modal={false}>
          <DropdownMenuTrigger asChild>
            <Button
              size="icon-xs"
              variant="ghost"
              className="pointer-events-none absolute top-1/2 right-0 -translate-y-1/2 cursor-pointer opacity-0 transition-opacity focus-visible:pointer-events-auto focus-visible:opacity-100 group-hover/item:pointer-events-auto group-hover/item:opacity-100 data-[state=open]:pointer-events-auto data-[state=open]:opacity-100 [@media(pointer:coarse)]:pointer-events-auto [@media(pointer:coarse)]:static [@media(pointer:coarse)]:translate-y-0 [@media(pointer:coarse)]:opacity-100"
              onClick={(e) => e.stopPropagation()}
            >
              <MoreHorizontal/>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="center"
            side="right"
          >
            {onMoveToProject && (
              <>
                <DropdownMenuSub>
                  <DropdownMenuSubTrigger className="cursor-pointer">
                    <FolderInput/>
                    {t('sessions.item.moveToProject')}
                  </DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    {projectOptions.length === 0 && (
                      <DropdownMenuItem disabled>{t('projects.empty')}</DropdownMenuItem>
                    )}
                    {projectOptions.map((project) => (
                      <DropdownMenuItem
                        key={project.project_id}
                        className="cursor-pointer"
                        disabled={session.project_id === project.project_id}
                        onClick={(e) => handleMove(e, project.project_id)}
                      >
                        {session.project_id === project.project_id ? <Check/> : <FolderInput/>}
                        <span className="truncate">{project.name}</span>
                      </DropdownMenuItem>
                    ))}
                    {session.project_id && (
                      <>
                        <DropdownMenuSeparator/>
                        <DropdownMenuItem
                          className="cursor-pointer"
                          onClick={(e) => handleMove(e, null)}
                        >
                          <Trash/>
                          {t('sessions.item.moveOut')}
                        </DropdownMenuItem>
                      </>
                    )}
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator/>
              </>
            )}
            {onRename && (
              <DropdownMenuItem
                className="cursor-pointer"
                onClick={handleRename}
              >
                <Pencil/>
                {t('common.rename')}
              </DropdownMenuItem>
            )}
            <DropdownMenuItem
              variant="destructive"
              className="cursor-pointer"
              onClick={handleDelete}
            >
              <Trash/>
              {t('common.delete')}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </ItemActions>
  )
}
