'use client'

import {useCallback, useEffect, useRef, useState} from 'react'
import {Check, FolderInput, Loader2, MessageCircle, MoreHorizontal, Pencil, Trash} from 'lucide-react'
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
import {Item, ItemActions, ItemContent, ItemMedia} from '@/components/ui/item'
import {Avatar, AvatarGroupCount} from '@/components/ui/avatar'
import {usePanelMenu} from '@/hooks/use-panel-menu'
import {useUiFeatures} from '@/hooks/use-ui-features'
import {useHydrated} from '@/hooks/use-hydrated'
import {useMotion} from '@/providers/motion-provider'
import {useI18n} from '@/i18n/provider'
import {cn, formatRelativeDate} from '@/lib/utils'
import {TASK_TYPE_CONFIG, taskTypeLabel} from '@/lib/labels/task-type'
import {sessionRunLabel, deriveSessionRunState} from '@/lib/labels/session-status'
import type {Project, Session} from '@/lib/api'

/** marquee 滚动速度(px/s): 由单份标题宽度换算动画时长, 保证长短标题滚速一致 */
const MARQUEE_SPEED_PX_PER_SEC = 40
/** 动画时长下限: 防极短标题(刚超出一两个字)滚得飞快 */
const MARQUEE_MIN_DURATION_SEC = 4

/**
 * 超长标题悬停无缝滚动(marquee)
 *
 * 结构: 容器(overflow-hidden) > 轨道(w-max, 内含两份相同标题) > 两份 span。
 * 每份副本自带 pr-8, 使「一份宽度 W」= 文本 + 间距; 轨道整体平移 50%(即一份宽度)后,
 * 第二份恰好落在第一份原来的位置, 循环回跳时画面完全一致 → 无缝。
 *
 * 动画只在悬停期间存在: 移入从头开始连续滚动, 移出直接撤掉动画 → 立即复位到起点。
 * (不要改成 animation-play-state: paused —— 暂停会把轨道冻结在滚到一半的位移上,
 * 移开后标题会停在中间而不是回到开头。)
 *
 * 仅当标题真的溢出容器时才动; 溢出宽度由 ResizeObserver 测量(首次观测即回调, 故无需在
 * effect 体内同步测量)。溢出时容器加右侧渐隐 mask: marquee 结构无法再用 text-overflow
 * 省略号, 硬切会像渲染错误。
 */
function HoverScrollText({ text, className }: { text: string; className?: string }) {
  const containerRef = useRef<HTMLParagraphElement>(null)
  const trackRef = useRef<HTMLSpanElement>(null)
  const { enabled: motionEnabled } = useMotion()
  // 首份标题的 ref: 副本仅在溢出时才渲染, 故不能再用「轨道宽度 / 2」推算单份宽度
  const firstCopyRef = useRef<HTMLSpanElement>(null)
  const [overflowing, setOverflowing] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [durationSec, setDurationSec] = useState(MARQUEE_MIN_DURATION_SEC)

  // 测量单份标题宽度(含副本间距)与容器可视宽度
  useEffect(() => {
    const container = containerRef.current
    const track = trackRef.current
    if (!container || !track) return

    const ro = new ResizeObserver(() => {
      const firstCopy = firstCopyRef.current
      if (!firstCopy) return
      // 用首份标题的实测宽度(含 pr-8 间距)而非「轨道宽度 / 2」:
      // 副本只在溢出时才渲染, 轨道宽度法在短标题下会算成一半宽度而误判
      const oneCopyWidth = firstCopy.getBoundingClientRect().width
      setOverflowing(oneCopyWidth > container.clientWidth)
      setDurationSec(Math.max(MARQUEE_MIN_DURATION_SEC, oneCopyWidth / MARQUEE_SPEED_PX_PER_SEC))
    })
    ro.observe(container)
    ro.observe(track)
    return () => ro.disconnect()
    // 无需依赖 text: 标题变化会改变轨道尺寸, 由 ResizeObserver 自动触发重测
  }, [])

  return (
    <p
      ref={containerRef}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className={cn('relative overflow-hidden', className)}
      style={overflowing
        ? { maskImage: 'linear-gradient(to right, #000 calc(100% - 20px), transparent)' }
        : undefined}
    >
      <span
        ref={trackRef}
        className="flex w-max whitespace-nowrap"
        style={overflowing && hovered && motionEnabled
          ? { animation: `title-marquee ${durationSec}s linear infinite` }
          : undefined}
      >
        {/* 间距只在溢出时加: 它是无缝回绕的对齐基准, 不加时短标题的宽度判定才准确 */}
        <span ref={firstCopyRef} className={cn(overflowing && 'pr-8')}>{text}</span>
        {/* 副本仅在标题溢出时才渲染 —— 否则容器放得下两份, 短标题会并排显示两遍;
            它只用于滚动衔接, 故对读屏隐藏避免重复播报 */}
        {overflowing && <span className="pr-8" aria-hidden>{text}</span>}
      </span>
    </p>
  )
}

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
  // 水合标记: 由 useSyncExternalStore 驱动, 替代 useEffect + setMounted
  const mounted = useHydrated()
  // 省略号菜单(点击展开): 菜单打开期间锁定左侧悬停浮层, 避免面板收起
  const {open: menuOpen, setMenuOpen} = usePanelMenu()
  const uiFeatures = useUiFeatures()
  const {t} = useI18n()

  const handleClick = useCallback(() => {
    onClick(session.session_id)
  }, [onClick, session.session_id])

  const handleDelete = useCallback((e: React.MouseEvent) => {
    e.stopPropagation()
    onDelete(session)
  }, [onDelete, session])

  // 移入项目: 菜单项在Portal中渲染, React合成事件仍会冒泡到条目onClick(跳转),
  // 故需显式阻止冒泡
  const handleMove = useCallback((e: React.MouseEvent, projectId: string | null) => {
    e.stopPropagation()
    onMoveToProject?.(session.session_id, projectId)
  }, [onMoveToProject, session.session_id])

  const dateLabel = formatRelativeDate(session.latest_message_at)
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
              className={`shrink-0 rounded px-1 py-0.5 text-[10px] leading-none ${
                runState === 'running'
                  ? 'bg-blue-50 text-blue-600 dark:bg-blue-950/40 dark:text-blue-400'
                  : runState === 'waiting'
                    ? 'bg-amber-50 text-amber-600 dark:bg-amber-950/40 dark:text-amber-400'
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
            <span className="flex items-center gap-0.5 text-[10px] px-1 py-0.5 rounded bg-green-50 dark:bg-green-950/40 text-green-600 dark:text-green-400 flex-shrink-0">
              <TaskIcon className="h-2.5 w-2.5"/>
              {taskSessionCount && taskSessionCount > 1
                ? t('sessions.item.taskCount', {count: taskSessionCount})
                : taskTypeLabel(taskType)}
            </span>
          )}
        </div>
      </ItemContent>
      {/* 右侧: 日期常显; 悬停(或菜单展开)时日期淡出并显示三点操作按钮 */}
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
                      {(projects || []).length === 0 && (
                        <DropdownMenuItem disabled>{t('projects.empty')}</DropdownMenuItem>
                      )}
                      {(projects || []).map((project) => (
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
                  onClick={(e) => {
                    // 菜单项在Portal中渲染, 合成事件仍会冒泡到条目onClick(跳转), 需显式阻止
                    e.stopPropagation()
                    onRename(session)
                  }}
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
    </Item>
  )
}
