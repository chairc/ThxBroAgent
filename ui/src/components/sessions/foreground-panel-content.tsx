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

import { useRouter } from 'next/navigation'
import { useEffect, useRef } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import {
  BookOpen,
  CalendarClock,
  ChevronRight,
  ListChecks,
  MoreHorizontal,
  Plus,
  Puzzle,
  Server,
  Sparkles,
  Users,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Kbd } from '@/components/ui/kbd'
import { useSidebar } from '@/components/ui/sidebar'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { SessionList } from '@/components/sessions/session-list'
import { ProjectList } from '@/components/projects/project-list'
import { CollapsibleBlock } from '@/components/chat/collapsible-block'
import { useI18n } from '@/i18n/provider'
import type { MessageKey, MessageParams } from '@/i18n/types'
import { useShortcutBindings } from '@/hooks/use-shortcut-bindings'
import { HOTKEY_MORE, HOTKEY_ROUTE_MAP } from '@/lib/ui/shortcuts'
import { comboFromKeyboardEvent, formatCombo } from '@/lib/ui/shortcut-bindings'
import type { ShortcutBindings } from '@/lib/ui/shortcut-bindings'
import { useAuth } from '@/providers/auth-provider'
import { useProjects } from '@/providers/projects-provider'
import { useSessions } from '@/hooks/use-sessions'
import { useAppSettings } from '@/providers/app-settings-provider'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { sessionApi } from '@/lib/api'
import { ApiError } from '@/lib/api/fetch'
import { toast } from 'sonner'

/** 基础功能条条目 */
type EntryItem = {
  key: string
  label: string
  icon: LucideIcon
  /** 点击行为(缺省=占位空链接) */
  onClick?: () => void
  /** 快捷键动作标识(键位可在设置中自定义; 未映射路由的字母只展示不响应按键) */
  hotkey?: string
  /** 悬停补充说明(不进入主标签, 避免侧栏变拥挤) */
  hint?: string
}

/** 基础功能条分组 */
type EntryGroup = {
  title: string
  items: EntryItem[]
}

/** 面板关心的侧栏导航显隐开关 */
export type PanelNav = {
  knowledge: boolean
  skills: boolean
  plugins: boolean
  more: boolean
}

/** 面板内需要的最小路由能力 */
export type PanelRouter = {
  push: (href: string) => void
}

/** 翻译函数签名(与 useI18n 的 t 一致) */
type Translate = (key: MessageKey, params?: MessageParams) => string

/**
 * 基础功能条统一样式: 横向长条 + 两端对齐(无边框, hover背景加深)
 *
 * 具名group(entry): Sidebar外层容器自带无名group, 无名group-hover会匹配到该祖先,
 * 导致鼠标在侧边栏任意位置时所有条目的快捷键一起显现; 具名后各自独立。
 */
export const ENTRY_BAR_CLASS =
  'group/entry flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm transition-colors hover:bg-sidebar-accent outline-none cursor-pointer'

/** 指针当前是否仍悬停在左侧面板上(菜单收起时决定是否连带收起悬停浮层) */
export function isPanelHovered(): boolean {
  if (typeof document === 'undefined') return false
  return Boolean(document.querySelector('[data-slot="sidebar-container"]')?.matches(':hover'))
}

/**
 * 判断按键是否发生在可编辑区域(输入框/文本域/下拉/富文本)
 *
 * 快捷键为全局监听, 需避免用户打字时被劫持: 例如在聊天输入框输入内容时
 * 按 Alt+N 不应跳转到新建任务页。
 */
function isEditableTarget(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  if (!el) return false
  return (
    el.tagName === 'INPUT' ||
    el.tagName === 'TEXTAREA' ||
    el.tagName === 'SELECT' ||
    el.isContentEditable
  )
}

/** 知识库入口显隐判定上下文 */
export type KnowledgeEntryVisibilityInput = {
  /** 后台导航配置中的知识库开关 */
  navKnowledge: boolean
  /** 资料库开关是否开启 */
  libraryEnabled: boolean
  /** 知识库读码 */
  canReadKnowledge: boolean
  /** 文件库读码 */
  canReadDrive: boolean
}

/**
 * 资料库开关开启时, 知识库入口升级为资料库(单入口双标签); 关闭时保持原知识库入口
 * 入口还需对应 asset 读码: 资料库需知识库或文件库任一读码, 关闭开关时仅知识库读码
 */
export function shouldShowKnowledgeEntry(input: KnowledgeEntryVisibilityInput): boolean {
  if (!input.navKnowledge) return false
  if (input.libraryEnabled) return input.canReadKnowledge || input.canReadDrive
  return input.canReadKnowledge
}

/** 基础功能入口构建上下文 */
export type EntryBuildInput = {
  t: Translate
  router: PanelRouter
  nav: PanelNav
  libraryEnabled: boolean
  discoveryEnabled: boolean
  taskLedgerEnabled: boolean
  showKnowledgeEntry: boolean
  canWriteTask: boolean
  canReadTaskOverview: boolean
  canReadAutomation: boolean
  canReadSkills: boolean
  canReadBots: boolean
  canReadServices: boolean
}

/** 平铺与分组入口共用的构建上下文 */
type EntryBuildShared = {
  t: Translate
  router: PanelRouter
  nav: PanelNav
  taskLedgerEntry: EntryItem
  knowledgeEntry: EntryItem
  showKnowledgeEntry: boolean
  taskLedgerEnabled: boolean
  canWriteTask: boolean
  canReadTaskOverview: boolean
  canReadAutomation: boolean
  canReadSkills: boolean
  canReadBots: boolean
  canReadServices: boolean
}

/** 构建平铺基础功能条(发现引导关闭) */
function buildLegacyEntryItems(ctx: EntryBuildShared): EntryItem[] {
  const { t, router, nav, taskLedgerEntry, knowledgeEntry, showKnowledgeEntry } = ctx
  return [
    ...(ctx.canWriteTask
      ? [{ key: 'new-task', label: t('nav.newTask'), icon: Plus, onClick: () => router.push('/'), hotkey: 'n' }]
      : []),
    ...(ctx.taskLedgerEnabled && ctx.canReadTaskOverview ? [taskLedgerEntry] : []),
    ...(ctx.canReadAutomation
      ? [{ key: 'automation', label: t('nav.automation'), icon: CalendarClock, onClick: () => router.push('/automation'), hotkey: 'a' }]
      : []),
    ...(showKnowledgeEntry ? [knowledgeEntry] : []),
    ...(nav.skills && ctx.canReadSkills
      ? [{ key: 'skill', label: t('nav.skills'), icon: Sparkles, onClick: () => router.push('/skills'), hotkey: 'j' }]
      : []),
    ...(ctx.canReadBots
      ? [{ key: 'bot-group', label: t('nav.bots'), icon: Users, onClick: () => router.push('/bots'), hotkey: 'b' }]
      : []),
    ...(nav.plugins ? [{ key: 'plugin', label: t('nav.plugins'), icon: Puzzle, hotkey: 'p' }] : []),
  ]
}

/** 构建按工作区 / 协作分组的基础功能条(发现引导开启) */
function buildGroupedEntryGroups(ctx: EntryBuildShared): EntryGroup[] {
  const { t, router, nav, taskLedgerEntry, knowledgeEntry, showKnowledgeEntry } = ctx
  return [
    {
      title: t('nav.groups.workspace'),
      items: [
        ...(ctx.canWriteTask
          ? [{ key: 'new-task', label: t('nav.newTask'), icon: Plus, onClick: () => router.push('/'), hotkey: 'n' }]
          : []),
        ...(ctx.taskLedgerEnabled && ctx.canReadTaskOverview ? [taskLedgerEntry] : []),
        ...(ctx.canReadAutomation
          ? [{
              key: 'automation',
              label: t('nav.automation'),
              icon: CalendarClock,
              onClick: () => router.push('/automation'),
              hotkey: 'a',
              hint: t('nav.automation.hint'),
            }]
          : []),
        ...(showKnowledgeEntry ? [knowledgeEntry] : []),
        ...(nav.skills && ctx.canReadSkills
          ? [{ key: 'skill', label: t('nav.skills'), icon: Sparkles, onClick: () => router.push('/skills'), hotkey: 'j' }]
          : []),
      ],
    },
    {
      title: t('nav.groups.collaboration'),
      items: [
        ...(ctx.canReadBots
          ? [{
              key: 'bot-group',
              label: t('nav.bots'),
              icon: Users,
              onClick: () => router.push('/bots'),
              hotkey: 'b',
              hint: t('nav.bots.hint'),
            }]
          : []),
        ...(ctx.canReadServices
          ? [{
              key: 'services',
              label: t('nav.services'),
              icon: Server,
              onClick: () => router.push('/services'),
              hint: t('nav.services.hint'),
            }]
          : []),
      ],
    },
  ]
}

/**
 * 构建基础功能条分组
 *
 * 快捷键统一 Alt+字母: 避开浏览器默认键(Firefox菜单F/E/V/S/B/T/H、Chrome的Alt+D/E/F/方向键)
 * 与 Windows 输入法切换(Alt+Shift/Ctrl+Shift)。
 */
export function buildEntryGroups(input: EntryBuildInput): EntryGroup[] {
  const taskLedgerEntry: EntryItem = {
    key: 'task-ledger',
    label: input.t('nav.taskLedger'),
    icon: ListChecks,
    onClick: () => input.router.push('/tasks'),
    hotkey: 't',
    hint: input.t('nav.taskLedger.hint'),
  }
  const knowledgeEntry: EntryItem = input.libraryEnabled
    ? {
        key: 'library',
        label: input.t('nav.library'),
        icon: BookOpen,
        onClick: () => input.router.push('/library'),
        hotkey: 'k',
      }
    : {
        key: 'knowledge',
        label: input.t('nav.knowledge'),
        icon: BookOpen,
        onClick: () => input.router.push('/knowledge'),
        hotkey: 'k',
      }
  const shared: EntryBuildShared = {
    t: input.t,
    router: input.router,
    nav: input.nav,
    taskLedgerEntry,
    knowledgeEntry,
    showKnowledgeEntry: input.showKnowledgeEntry,
    taskLedgerEnabled: input.taskLedgerEnabled,
    canWriteTask: input.canWriteTask,
    canReadTaskOverview: input.canReadTaskOverview,
    canReadAutomation: input.canReadAutomation,
    canReadSkills: input.canReadSkills,
    canReadBots: input.canReadBots,
    canReadServices: input.canReadServices,
  }
  if (!input.discoveryEnabled) {
    return [{ title: '', items: buildLegacyEntryItems(shared) }]
  }
  return buildGroupedEntryGroups(shared)
}

/** 全局快捷键监听参数 */
type PanelShortcutOptions = {
  router: PanelRouter
  nav: PanelNav
  shortcutBindings: ShortcutBindings
  setMoreOpen: Dispatch<SetStateAction<boolean>>
  canWriteTask: boolean
  canReadTaskOverview: boolean
  canReadAutomation: boolean
  showKnowledgeEntry: boolean
  canReadSkills: boolean
  canReadBots: boolean
}

/**
 * 注册前台导航全局快捷键监听
 *
 * 键位来自可自定义绑定(默认 Alt+字母), 用 event.code 生成组合键:
 * macOS 上 Alt+字母的 event.key 是特殊字符(Option+N → ˜), 而 code 恒为 KeyX。
 * 可编辑区域内不劫持按键, 避免用户打字时误触发跳转。
 */
function usePanelShortcuts({
  router,
  nav,
  shortcutBindings,
  setMoreOpen,
  canWriteTask,
  canReadTaskOverview,
  canReadAutomation,
  showKnowledgeEntry,
  canReadSkills,
  canReadBots,
}: PanelShortcutOptions) {
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (isEditableTarget(event.target)) return

      const combo = comboFromKeyboardEvent(event)
      if (!combo) return

      const actionId = Object.keys(shortcutBindings).find((id) => shortcutBindings[id] === combo)
      if (!actionId) return

      if (actionId === HOTKEY_MORE) {
        if (!nav.more) return
        event.preventDefault()
        setMoreOpen((open) => !open)
        return
      }

      // 被后台隐藏的条目同样不响应快捷键
      if ((actionId === 'k' && !nav.knowledge) || (actionId === 'j' && !nav.skills)) return

      // 导航快捷键与入口显隐保持一致: 无对应 asset 权限的页面不跳转
      const shortcutAllowed: Record<string, boolean> = {
        n: canWriteTask,
        t: canReadTaskOverview,
        a: canReadAutomation,
        k: showKnowledgeEntry,
        j: nav.skills && canReadSkills,
        b: canReadBots,
      }
      if (actionId in shortcutAllowed && !shortcutAllowed[actionId]) return

      const route = HOTKEY_ROUTE_MAP[actionId]
      if (!route) return
      event.preventDefault()
      router.push(route)
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [
    router,
    nav.knowledge,
    nav.skills,
    nav.more,
    shortcutBindings,
    setMoreOpen,
    canWriteTask,
    canReadTaskOverview,
    canReadAutomation,
    showKnowledgeEntry,
    canReadSkills,
    canReadBots,
  ])
}

/** 基础功能条属性 */
type NavEntryBarProps = {
  entryGroups: EntryGroup[]
  shortcutBindings: ShortcutBindings
  showMore: boolean
  showPlugins: boolean
  discoveryEnabled: boolean
  canReadServices: boolean
  moreOpen: boolean
  onMoreOpenChange: (open: boolean) => void
  onMoreMouseEnter: () => void
  onMoreMouseLeave: () => void
}

/** 基础功能条: 按分组渲染入口与「更多」下拉菜单 */
function NavEntryBar({
  entryGroups,
  shortcutBindings,
  showMore,
  showPlugins,
  discoveryEnabled,
  canReadServices,
  moreOpen,
  onMoreOpenChange,
  onMoreMouseEnter,
  onMoreMouseLeave,
}: NavEntryBarProps) {
  const router = useRouter()
  const { t } = useI18n()

  return (
    <div className="flex flex-col gap-1 shrink-0">
      {entryGroups.map((group) => (
        <div key={group.title || 'legacy'} className="flex flex-col gap-1">
          {group.title && (
            <div className="px-2 pb-0.5 pt-1 text-xs font-medium tracking-wide text-muted-foreground/70">
              {group.title}
            </div>
          )}
          {group.items.map((item) => (
            <button
              key={item.key}
              type="button"
              title={item.hint || (item.onClick ? item.label : t('nav.unavailable', { label: item.label }))}
              onClick={item.onClick}
              className={ENTRY_BAR_CLASS}
            >
              <span className="flex items-center gap-2 min-w-0">
                <item.icon className="h-4 w-4 shrink-0 text-muted-foreground" />
                <span className="truncate">{item.label}</span>
              </span>
              {item.hotkey && shortcutBindings[item.hotkey] && (
                <Kbd className="ml-auto shrink-0 opacity-0 transition-opacity group-hover/entry:opacity-100">
                  {formatCombo(shortcutBindings[item.hotkey])}
                </Kbd>
              )}
            </button>
          ))}
        </div>
      ))}

      {/* 更多: 鼠标悬停自动展开下拉菜单(Alt+M 亦可切换), 显隐由后台配置控制 */}
      {/* modal=false: 菜单打开时不屏蔽外部指针事件, 否则触发按钮会立刻收到 mouseleave 造成开关抖动 */}
      {showMore && (
        <DropdownMenu open={moreOpen} modal={false} onOpenChange={onMoreOpenChange}>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className={ENTRY_BAR_CLASS}
              onMouseEnter={onMoreMouseEnter}
              onMouseLeave={onMoreMouseLeave}
            >
              <span className="flex items-center gap-2 min-w-0">
                <MoreHorizontal className="h-4 w-4 shrink-0 text-muted-foreground" />
                <span className="truncate">{t('nav.more')}</span>
              </span>
              {shortcutBindings[HOTKEY_MORE] && (
                <Kbd className="ml-auto shrink-0 opacity-0 transition-opacity group-hover/entry:opacity-100">
                  {formatCombo(shortcutBindings[HOTKEY_MORE])}
                </Kbd>
              )}
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="start"
            side="right"
            onMouseEnter={onMoreMouseEnter}
            onMouseLeave={onMoreMouseLeave}
          >
            {!discoveryEnabled && canReadServices && (
              <DropdownMenuItem className="cursor-pointer" onClick={() => router.push('/services')}>
                {t('nav.more.services')}
              </DropdownMenuItem>
            )}
            {discoveryEnabled && showPlugins && (
              <DropdownMenuItem disabled>{t('nav.more.pluginUnavailable')}</DropdownMenuItem>
            )}
            <DropdownMenuItem disabled>{t('nav.more.comingSoon')}</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </div>
  )
}

/** 任务区属性 */
type TaskSectionProps = {
  activeProject?: { name: string }
  visibleTaskCount: number
  tasksCollapsed: boolean
  onToggleCollapsed: () => void
  quickNewEnabled: boolean
  canWriteTask: boolean
  onQuickNew: () => void
  onClearProjectFilter: () => void
}

/** 任务区: 标题(可收起)、一键新建会话与任务列表 */
function TaskSection({
  activeProject,
  visibleTaskCount,
  tasksCollapsed,
  onToggleCollapsed,
  quickNewEnabled,
  canWriteTask,
  onQuickNew,
  onClearProjectFilter,
}: TaskSectionProps) {
  const { t } = useI18n()

  return (
    <div className={`flex flex-col min-h-0 ${tasksCollapsed ? 'shrink-0' : 'flex-1'}`}>
      <div className="flex items-center justify-between px-2 mb-1 shrink-0">
        <button
          type="button"
          title={tasksCollapsed ? t('nav.sessions.expand') : t('nav.sessions.collapse')}
          onClick={onToggleCollapsed}
          className="flex items-center gap-1 min-w-0 text-sm font-medium text-muted-foreground hover:text-foreground cursor-pointer"
        >
          <ChevronRight
            className={`h-3 w-3 shrink-0 transition-transform ${tasksCollapsed ? '' : 'rotate-90'}`}
          />
          <span className="truncate">
             {t('nav.sessions.title')}
            {activeProject ? ` · ${activeProject.name}` : ''}
            <span className="ml-1 text-muted-foreground">{visibleTaskCount}</span>
          </span>
        </button>
        <div className="flex items-center gap-1 shrink-0">
          {quickNewEnabled && canWriteTask && (
            <button
              type="button"
              data-testid="new-session-quick"
              title={t('nav.sessions.newSession')}
              aria-label={t('nav.sessions.newSessionAria')}
              onClick={onQuickNew}
              className="flex h-5 w-5 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          )}
          {activeProject && (
            <button
              type="button"
              title={t('nav.sessions.clearFilter')}
              onClick={onClearProjectFilter}
              className="flex items-center gap-0.5 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
            >
              <X className="h-3 w-3" />
              {t('nav.sessions.clear')}
            </button>
          )}
        </div>
      </div>
      <CollapsibleBlock
        expanded={!tasksCollapsed}
        className={tasksCollapsed ? 'shrink-0' : 'flex-1 min-h-0'}
      >
        <div className="h-full overflow-y-auto">
          <SessionList />
        </div>
      </CollapsibleBlock>
    </div>
  )
}

/** 前台侧栏内容区属性: 折叠与更多菜单状态提升到面板层, 管理台/前台切换不重置 */
type ForegroundPanelContentProps = {
  tasksCollapsed: boolean
  setTasksCollapsed: Dispatch<SetStateAction<boolean>>
  moreOpen: boolean
  setMoreOpen: Dispatch<SetStateAction<boolean>>
}

/**
 * 前台侧栏内容区
 *
 * 渲染左侧面板进入前台时的三段内容:
 *  1. 基础功能: 新建任务 / 任务总览 / 自动化 / 知识库或资料库 / 技能 / Bot 群聊 / 插件与「更多」
 *  2. 项目: 新建项目, 并把对话(会话)移入项目
 *  3. 任务: 当前用户的全部对话(选中项目时按项目过滤)
 *
 * 同步监听前台导航快捷键, 快捷键权限与入口显隐保持一致。
 */
export function ForegroundPanelContent({
  tasksCollapsed,
  setTasksCollapsed,
  moreOpen,
  setMoreOpen,
}: ForegroundPanelContentProps) {
  const router = useRouter()
  const { t } = useI18n()
  const { can } = useAuth()
  // 前台 asset 权限：入口按读码显隐，新建任务需写码
  const canReadTask = can('asset.task.read')
  const canWriteTask = can('asset.task.write')
  const canReadTaskOverview = can('asset.task.overview.read')
  const canReadAutomation = can('asset.automation.read')
  const canReadKnowledge = can('asset.library.knowledge.read')
  const canReadDrive = can('asset.library.drive.read')
  const canReadSkills = can('asset.skill.read')
  const canReadBots = can('asset.bot.read')
  const canReadServices = can('asset.mcp.read') || can('asset.a2a.read')
  const { nav } = useAppSettings()
  const { sessions, prependSession } = useSessions()
  const { projects, activeProjectId, setActiveProjectId } = useProjects()
  // 悬停浮层: 收起态下「更多」菜单展开期间需锁定浮层(菜单浮在面板之外)
  const { open: sidebarOpen, isMobile, openPeek, closePeekSoon, setPeekHold } = useSidebar()
  const shortcutBindings = useShortcutBindings()
  const uiFeatures = useUiFeatures()
  const discoveryEnabled = uiFeatures.discovery_guide
  const taskLedgerEnabled = uiFeatures.task_ledger
  const quickNewSessionEnabled = uiFeatures.parallel_dispatch
  // 悬停收起的延迟定时器: 留出鼠标从按钮移入菜单的过渡时间
  const moreCloseTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  // 同步锁: 连点只创建一条, 避免产生多个空会话
  const quickCreateLockRef = useRef(false)
  const activeProject = projects.find((p) => p.project_id === activeProjectId)
  const visibleTaskCount = activeProjectId
    ? sessions.filter((s) => s.project_id === activeProjectId).length
    : sessions.length

  const showKnowledgeEntry = shouldShowKnowledgeEntry({
    navKnowledge: nav.knowledge,
    libraryEnabled: uiFeatures.library,
    canReadKnowledge,
    canReadDrive,
  })
  const entryGroups = buildEntryGroups({
    t,
    router,
    nav,
    libraryEnabled: uiFeatures.library,
    discoveryEnabled,
    taskLedgerEnabled,
    showKnowledgeEntry,
    canWriteTask,
    canReadTaskOverview,
    canReadAutomation,
    canReadSkills,
    canReadBots,
    canReadServices,
  })

  usePanelShortcuts({
    router,
    nav,
    shortcutBindings,
    setMoreOpen,
    canWriteTask,
    canReadTaskOverview,
    canReadAutomation,
    showKnowledgeEntry,
    canReadSkills,
    canReadBots,
  })

  /** 展开「更多」菜单(取消待执行的收起) */
  const openMoreMenu = () => {
    if (moreCloseTimerRef.current) {
      clearTimeout(moreCloseTimerRef.current)
      moreCloseTimerRef.current = null
    }
    setMoreOpen(true)
    // 收起态(悬停浮层)下: 保持浮层可见, 便于鼠标移入右侧菜单
    if (!sidebarOpen && !isMobile) {
      openPeek()
      setPeekHold(true)
    }
  }

  /** 延迟收起「更多」菜单(鼠标移出按钮后仍可移入菜单继续操作) */
  const closeMoreMenuSoon = () => {
    if (moreCloseTimerRef.current) clearTimeout(moreCloseTimerRef.current)
    moreCloseTimerRef.current = setTimeout(() => {
      setMoreOpen(false)
      setPeekHold(false)
      // 鼠标已移回面板内则保持浮层, 由面板自身的 mouseleave 负责收起
      if (!sidebarOpen && !isMobile && !isPanelHovered()) closePeekSoon()
      moreCloseTimerRef.current = null
    }, 150)
  }

  // 卸载时清理待执行的收起定时器
  useEffect(
    () => () => {
      if (moreCloseTimerRef.current) clearTimeout(moreCloseTimerRef.current)
    },
    []
  )

  const handleMoreOpenChange = (open: boolean) => {
    setMoreOpen(open)
    if (!open) {
      setPeekHold(false)
      if (!sidebarOpen && !isMobile) closePeekSoon()
    }
  }

  /**
   * 一键新建会话: 不发送首条消息, 直接进入可输入状态的空会话。
   * 与首页发送走同一创建接口; 不读取、不阻塞任何正在执行的任务。
   */
  const handleQuickNewSession = async () => {
    if (!canWriteTask) return
    if (quickCreateLockRef.current) return
    quickCreateLockRef.current = true
    try {
      const created = await sessionApi.createSession()
      prependSession(created)
      router.push(`/sessions/${created.session_id}`)
    } catch (error) {
      // 按结构化的 429 判定配额超限, 不解析 msg 文本(文案随请求语言变化)
      if (error instanceof ApiError && error.code === 429) {
        toast.error(t('nav.sessions.limitReached'), {
          action: { label: t('nav.sessions.goToLedger'), onClick: () => router.push('/tasks') },
        })
      } else {
        toast.error(error instanceof Error ? error.message : t('nav.sessions.createFailed'))
      }
    } finally {
      quickCreateLockRef.current = false
    }
  }

  return (
    <>
      <NavEntryBar
        entryGroups={entryGroups}
        shortcutBindings={shortcutBindings}
        showMore={nav.more}
        showPlugins={nav.plugins}
        discoveryEnabled={discoveryEnabled}
        canReadServices={canReadServices}
        moreOpen={moreOpen}
        onMoreOpenChange={handleMoreOpenChange}
        onMoreMouseEnter={openMoreMenu}
        onMoreMouseLeave={closeMoreMenuSoon}
      />
      <ProjectList />
      {canReadTask && (
        <TaskSection
          activeProject={activeProject}
          visibleTaskCount={visibleTaskCount}
          tasksCollapsed={tasksCollapsed}
          onToggleCollapsed={() => setTasksCollapsed((v) => !v)}
          quickNewEnabled={quickNewSessionEnabled}
          canWriteTask={canWriteTask}
          onQuickNew={() => void handleQuickNewSession()}
          onClearProjectFilter={() => setActiveProjectId(null)}
        />
      )}
    </>
  )
}
