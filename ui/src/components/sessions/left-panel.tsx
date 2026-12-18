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

import { usePathname, useRouter } from 'next/navigation'
import Link from 'next/link'
import { Suspense, useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  BookOpen,
  CalendarClock,
  ChevronRight,
  ChevronUp,
  CircleHelp,
  Github,
  ListChecks,
  LogIn,
  LogOut,
  MoreHorizontal,
  Plus,
  Puzzle,
  Server,
  Settings,
  Settings2,
  Sparkles,
  SunMoon,
  User,
  Users,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Sidebar, SidebarContent, SidebarFooter, SidebarHeader } from '@/components/ui/sidebar'
import { useSidebar } from '@/components/ui/sidebar'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Separator } from '@/components/ui/separator'
import { Kbd } from '@/components/ui/kbd'
import { Skeleton } from '@/components/ui/skeleton'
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
import { SessionList } from '@/components/sessions/session-list'
import { ProjectList } from '@/components/projects/project-list'
import { ThemeModeMenuItems, ThemeToggle } from '@/components/toggles/theme-toggle'
import { LocaleMenuItems } from '@/components/toggles/locale-toggle'
import { MotionToggle } from '@/components/toggles/motion-toggle'
import { CollapsibleBlock } from '@/components/chat/collapsible-block'
import { AdminNavTree } from '@/components/admin/admin-nav-tree'
import { SettingsDialog } from '@/components/settings/settings-dialog'
import type { SettingsSectionId } from '@/components/settings/settings-nav'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { useShortcutBindings } from '@/hooks/use-shortcut-bindings'
import { HOTKEY_MORE, HOTKEY_ROUTE_MAP } from '@/lib/ui/shortcuts'
import { comboFromKeyboardEvent, formatCombo } from '@/lib/ui/shortcut-bindings'
import { playPanelEnter } from '@/lib/ui/motion-transition'
import { useAuth } from '@/providers/auth-provider'
import { useProjects } from '@/providers/projects-provider'
import { useSessions } from '@/hooks/use-sessions'
import { useAppLogoUrl, useAppSettings } from '@/providers/app-settings-provider'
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

/**
 * 基础功能条统一样式: 横向长条 + 两端对齐(无边框, hover背景加深)
 *
 * 具名group(entry): Sidebar外层容器自带无名group, 无名group-hover会匹配到该祖先,
 * 导致鼠标在侧边栏任意位置时所有条目的快捷键一起显现; 具名后各自独立。
 */
const ENTRY_BAR_CLASS =
  'group/entry flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm transition-colors hover:bg-sidebar-accent outline-none cursor-pointer'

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

/**
 * 左侧面板
 *
 * 竖向四段式布局:
 *  1. 基础功能: 新建任务 / 自动化任务 / 知识库 / 技能 / 插件 / 更多
 *  2. 项目: 新建项目, 并把对话(会话)移入项目
 *  3. 任务: 当前用户的全部对话(选中项目时按项目过滤)
 *  4. 个人信息: 点击左下角弹出菜单(设置/系统管理/登录/退出登录)
 *
 * 进入管理台(`/admin` 或组织管理 `/organization`)时切换为管理台样式:
 * 三段内容替换为系统管理树形导航, 左下角提供「返回前台」按钮并保留用户菜单;
 * 离开后恢复原前台结构。平台管理员走 /admin, 组织 owner/admin 走 /organization。
 */
export function LeftPanel() {
  const router = useRouter()
  const pathname = usePathname()
  const { t } = useI18n()
  const { user, logout, isAdmin, isOrgManager, isAuthenticated, can } = useAuth()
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
  // 管理入口: 平台管理员进 /admin; 组织 owner/admin 进独立的 /organization (URL 与平台管理区分)
  const canEnterAdmin = isAdmin || isOrgManager
  const isOrgOnlyManager = isOrgManager && !isAdmin
  const adminHome = isOrgOnlyManager ? '/organization' : '/admin'
  // 管理台样式: 平台管理员在 /admin, 组织管理员在 /organization, 与路由守卫保持同一判定
  const isAdminConsole = canEnterAdmin && (
    pathname.startsWith('/admin')
    || (isOrgOnlyManager && pathname.startsWith('/organization'))
  )
  const isSuperAdmin = user?.role === 'super_admin'
  const {
    app_name: appName,
    app_header_mode: headerMode,
    app_banner: bannerUrl,
    app_banner_dark: bannerDarkUrl,
    app_logo_dark: logoDarkUrl,
    nav,
  } = useAppSettings()
  const logoUrl = useAppLogoUrl()
  const { sessions, prependSession } = useSessions()
  const { projects, activeProjectId, setActiveProjectId } = useProjects()
  // 悬停浮层: 收起态下「更多」菜单展开期间需锁定浮层(菜单浮在面板之外)
  const { open: sidebarOpen, isMobile, openPeek, closePeekSoon, setPeekHold } = useSidebar()
  // 任务区收起状态(点击「任务」标题切换)
  const [tasksCollapsed, setTasksCollapsed] = useState(false)
  // 「更多」下拉菜单受控状态(悬停自动展开/Alt+M 可切换)
  const [moreOpen, setMoreOpen] = useState(false)
  // 设置窗口开关(左下角齿轮行触发)
  const [settingsOpen, setSettingsOpen] = useState(false)
  // 设置窗口默认面板(第三方关联回调后自动打开个人主页)
  const [settingsSection, setSettingsSection] = useState<SettingsSectionId>('general')
  // 悬停收起的延迟定时器: 留出鼠标从按钮移入菜单的过渡时间
  const moreCloseTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  // 管理台 / 前台切换时对侧栏内容播放一次过渡, 不重建会话与项目数据
  const sidebarContentRef = useRef<HTMLDivElement>(null)
  const { enabled: motionEnabled } = useMotion()
  const previousAdminConsoleRef = useRef(isAdminConsole)

  // 第三方关联完成后回到 /?settings=profile: 自动打开设置并定位到个人主页;
  // 无可用模型时聊天选择器/设置面板也会带 ?settings=customModel 直达自定义模型
  useEffect(() => {
    if (typeof window === 'undefined') return
    const target = new URLSearchParams(window.location.search).get('settings')
    const section: SettingsSectionId | null =
      target === 'profile' || target === 'customModel' ? target : null
    if (!section) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 挂载时按回调页携带的 query 打开设置
    setSettingsSection(section)
    setSettingsOpen(true)
    window.history.replaceState(null, '', window.location.pathname)
  }, [])

  // 聊天选择器「未配置模型」: 局部事件打开设置-自定义模型(不跳路由, 保留当前会话)
  useEffect(() => {
    const handler = (event: Event) => {
      const section = (event as CustomEvent<{ section?: string }>).detail?.section
      if (section !== 'customModel' && section !== 'plan') return
      setSettingsSection(section)
      setSettingsOpen(true)
    }
    window.addEventListener('app:open-settings', handler)
    return () => window.removeEventListener('app:open-settings', handler)
  }, [])

  /** 指针当前是否仍悬停在左侧面板上(菜单收起时决定是否连带收起悬停浮层) */
  const isPanelHovered = () =>
    typeof document !== 'undefined' &&
    Boolean(document.querySelector('[data-slot="sidebar-container"]')?.matches(':hover'))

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

  // 前台 / 管理台切换: 对侧栏内容播放一次横向淡入, 避免面板内容瞬间跳变
  useEffect(() => {
    if (previousAdminConsoleRef.current === isAdminConsole) return
    previousAdminConsoleRef.current = isAdminConsole
    if (!motionEnabled) return
    playPanelEnter(sidebarContentRef.current, isAdminConsole ? 'left' : 'right')
  }, [isAdminConsole, motionEnabled])

  const activeProject = projects.find((p) => p.project_id === activeProjectId)
  const visibleTaskCount = activeProjectId
    ? sessions.filter((s) => s.project_id === activeProjectId).length
    : sessions.length

  // U6: 发现引导开关决定基础功能条布局(分组/平铺)
  const uiFeatures = useUiFeatures()
  const discoveryEnabled = uiFeatures.discovery_guide
  // 助理层P0: 任务总览入口(默认关闭, 关闭时与改动前完全一致)
  const taskLedgerEnabled = uiFeatures.task_ledger
  // 助理层: 运行中也能一键新建独立会话(默认关闭, 关闭时入口不渲染)
  const quickNewSessionEnabled = uiFeatures.parallel_dispatch
  // 同步锁: 连点只创建一条, 避免产生多个空会话
  const quickCreateLockRef = useRef(false)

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

  const taskLedgerEntry: EntryItem = {
    key: 'task-ledger',
    label: t('nav.taskLedger'),
    icon: ListChecks,
    onClick: () => router.push('/tasks'),
    hotkey: 't',
    hint: t('nav.taskLedger.hint'),
  }

  // 资料库开关开启时, 知识库入口升级为资料库(单入口双标签); 关闭时保持原知识库入口
  // 入口还需对应 asset 读码: 资料库需知识库或文件库任一读码, 关闭开关时仅知识库读码
  const showKnowledgeEntry = nav.knowledge && (
    uiFeatures.library ? (canReadKnowledge || canReadDrive) : canReadKnowledge
  )
  const knowledgeEntry: EntryItem = uiFeatures.library
    ? {
        key: 'library',
        label: t('nav.library'),
        icon: BookOpen,
        onClick: () => router.push('/library'),
        hotkey: 'k',
      }
    : {
        key: 'knowledge',
        label: t('nav.knowledge'),
        icon: BookOpen,
        onClick: () => router.push('/knowledge'),
        hotkey: 'k',
      }

  // 基础功能: 知识库/技能/插件显隐由后台「通用配置」控制(DB > config.yaml > 代码默认值)
  // 同时按前台 asset 读/写码过滤入口: 无读码隐藏入口, 新建任务需写码
  // 快捷键统一 Alt+字母: 避开浏览器默认键(Firefox菜单F/E/V/S/B/T/H、Chrome的Alt+D/E/F/方向键)
  // 与 Windows 输入法切换(Alt+Shift/Ctrl+Shift)
  const legacyEntryItems: EntryItem[] = [
    ...(canWriteTask
      ? [{ key: 'new-task', label: t('nav.newTask'), icon: Plus, onClick: () => router.push('/'), hotkey: 'n' }]
      : []),
    ...(taskLedgerEnabled && canReadTaskOverview ? [taskLedgerEntry] : []),
    ...(canReadAutomation
      ? [{ key: 'automation', label: t('nav.automation'), icon: CalendarClock, onClick: () => router.push('/automation'), hotkey: 'a' }]
      : []),
    ...(showKnowledgeEntry ? [knowledgeEntry] : []),
    ...(nav.skills && canReadSkills
      ? [{ key: 'skill', label: t('nav.skills'), icon: Sparkles, onClick: () => router.push('/skills'), hotkey: 'j' }]
      : []),
    ...(canReadBots
      ? [{ key: 'bot-group', label: t('nav.bots'), icon: Users, onClick: () => router.push('/bots'), hotkey: 'b' }]
      : []),
    ...(nav.plugins ? [{ key: 'plugin', label: t('nav.plugins'), icon: Puzzle, hotkey: 'p' }] : []),
  ]

  // 基础功能: 按"工作区 / 协作"分组, 让 Bot 群聊与我的服务不再藏在"更多"里
  // 快捷键统一 Alt+字母: 避开浏览器默认键(Firefox菜单F/E/V/S/B/T/H、Chrome的Alt+D/E/F/方向键)
  // 与 Windows 输入法切换(Alt+Shift/Ctrl+Shift)
  const groupedEntryGroups: Array<{ title: string; items: EntryItem[] }> = [
    {
      title: t('nav.groups.workspace'),
      items: [
        ...(canWriteTask
          ? [{ key: 'new-task', label: t('nav.newTask'), icon: Plus, onClick: () => router.push('/'), hotkey: 'n' }]
          : []),
        ...(taskLedgerEnabled && canReadTaskOverview ? [taskLedgerEntry] : []),
        ...(canReadAutomation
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
        ...(nav.skills && canReadSkills
          ? [{ key: 'skill', label: t('nav.skills'), icon: Sparkles, onClick: () => router.push('/skills'), hotkey: 'j' }]
          : []),
      ],
    },
    {
      title: t('nav.groups.collaboration'),
      items: [
        ...(canReadBots
          ? [{
              key: 'bot-group',
              label: t('nav.bots'),
              icon: Users,
              onClick: () => router.push('/bots'),
              hotkey: 'b',
              hint: t('nav.bots.hint'),
            }]
          : []),
        ...(canReadServices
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

  const entryGroups: Array<{ title: string; items: EntryItem[] }> = discoveryEnabled
    ? groupedEntryGroups
    : [{ title: '', items: legacyEntryItems }]

  // 快捷键自定义绑定(设置 → 快捷键): 侧栏键位提示与全局监听共用同一份组合键
  const shortcutBindings = useShortcutBindings()

  // 全局快捷键监听
  // 键位来自可自定义绑定(默认 Alt+字母), 用 event.code 生成组合键:
  // macOS 上 Alt+字母的 event.key 是特殊字符(Option+N → ˜), 而 code 恒为 KeyX。
  // 可编辑区域内不劫持按键, 避免用户打字时误触发跳转。
  useEffect(() => {
    // 管理台内不响应前台导航快捷键, 避免被带出当前页面
    if (isAdminConsole) return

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
    isAdminConsole,
    canWriteTask,
    canReadTaskOverview,
    canReadAutomation,
    showKnowledgeEntry,
    canReadSkills,
    canReadBots,
  ])

  /**
   * 图标 + 平台名称
   *
   * 深色 LOGO 通过 Tailwind dark: 变体渲染, 跟随 .dark 类自动切换外观,
   * 避免 JS 读取主题导致水合前后闪烁; 未配置深色 LOGO 时沿用浅色版本。
   */
  const brandIconText = (
    <>
      {logoDarkUrl ? (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={logoUrl}
            alt={appName}
            width={24}
            height={24}
            className="h-6 w-6 shrink-0 rounded object-cover dark:hidden"
          />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={logoDarkUrl}
            alt={appName}
            width={24}
            height={24}
            className="hidden h-6 w-6 shrink-0 rounded object-cover dark:block"
          />
        </>
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={logoUrl}
          alt={appName}
          width={24}
          height={24}
          className="h-6 w-6 shrink-0 rounded object-cover"
        />
      )}
      <span className="truncate text-sm font-semibold">{appName}</span>
    </>
  )

  return (
    <Sidebar>
      {/* 面板自身不再放展开/收起按钮: 统一由各页面左上角的按钮控制 */}
      {/* 高度与会话页 header 对齐: 60px(标题 28 + 副标题 16 + py-2 16) */}
      <SidebarHeader className="flex-row items-center justify-between h-[60px] shrink-0 px-2">
        {/* Logo 位: 后台可切换「Banner 图片」或「图标 + 名称」, 点击回到新建任务页 */}
        {headerMode === 'banner' && (bannerUrl || bannerDarkUrl) ? (
          <Link
            href={isAdminConsole ? adminHome : '/'}
            title={appName}
            className="flex min-w-0 flex-1 items-center rounded-md px-1 py-0.5 outline-none transition-opacity hover:opacity-80"
          >
            {/* Banner 单图: 按原始宽高比自适应(限高保持与标题栏对齐, 限宽避免挤压主题切换) */}
            {bannerUrl ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={bannerUrl}
                alt={appName}
                className={`h-auto max-h-10 w-auto max-w-full object-contain ${bannerDarkUrl ? 'dark:hidden' : ''}`}
              />
            ) : (
              // 仅配置深色 Banner 时, 浅色外观回退图标 + 文字
              <span className="flex min-w-0 items-center gap-2 dark:hidden">{brandIconText}</span>
            )}
            {bannerDarkUrl && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={bannerDarkUrl}
                alt={appName}
                className="hidden h-auto max-h-10 w-auto max-w-full object-contain dark:block"
              />
            )}
          </Link>
        ) : (
          <Link
            href={isAdminConsole ? adminHome : '/'}
            title={appName}
            className="flex min-w-0 items-center gap-2 rounded-md px-1 py-0.5 outline-none transition-opacity hover:opacity-80"
          >
            {brandIconText}
          </Link>
        )}
        {/* 主题切换(点击展开): 菜单展开期间锁定浮层, 避免鼠标移入菜单时面板收起 */}
        <ThemeToggle
          onOpenChange={(open) => {
            if (sidebarOpen || isMobile) return
            if (open) {
              openPeek()
              setPeekHold(true)
            } else {
              setPeekHold(false)
              // 鼠标已移回面板内则保持浮层, 由面板自身的 mouseleave 负责收起
              if (!isPanelHovered()) closePeekSoon()
            }
          }}
        />
      </SidebarHeader>

      <SidebarContent className="p-2 gap-3 overflow-hidden">
        <div ref={sidebarContentRef} className="flex min-h-0 flex-1 flex-col gap-3">
        {isAdminConsole ? (
          <div className="flex min-h-0 flex-1 flex-col gap-2">
            <div className="flex items-center justify-between gap-2 px-2 pt-1">
              <span className="text-xs font-medium tracking-wide text-muted-foreground">
                {t('admin.system.panel.title')}
              </span>
              {isSuperAdmin && (
                <span className="rounded bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary">
                  {t('admin.system.role.superAdmin')}
                </span>
              )}
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto">
              {/* Suspense: AdminNavTree 读取 ?tab=, 避免预渲染 CSR bailout */}
              <Suspense
                fallback={
                  <div className="flex flex-col gap-1 px-1">
                    <Skeleton className="h-7 w-full" />
                    <Skeleton className="h-7 w-full" />
                    <Skeleton className="h-7 w-full" />
                  </div>
                }
              >
                <AdminNavTree />
              </Suspense>
            </div>
          </div>
        ) : (
          <>
        {/* 第一部分: 基础功能条(按工作区/协作分组, hover 时最右显示快捷键) */}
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
          {nav.more && (
            <DropdownMenu
              open={moreOpen}
              modal={false}
              onOpenChange={(open) => {
                setMoreOpen(open)
                if (!open) {
                  setPeekHold(false)
                  if (!sidebarOpen && !isMobile) closePeekSoon()
                }
              }}
            >
              <DropdownMenuTrigger asChild>
                <button
                  type="button"
                  className={ENTRY_BAR_CLASS}
                  onMouseEnter={openMoreMenu}
                  onMouseLeave={closeMoreMenuSoon}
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
                onMouseEnter={openMoreMenu}
                onMouseLeave={closeMoreMenuSoon}
              >
                {!discoveryEnabled && canReadServices && (
                  <DropdownMenuItem className="cursor-pointer" onClick={() => router.push('/services')}>
                    {t('nav.more.services')}
                  </DropdownMenuItem>
                )}
                {discoveryEnabled && nav.plugins && (
                  <DropdownMenuItem disabled>{t('nav.more.pluginUnavailable')}</DropdownMenuItem>
                )}
                <DropdownMenuItem disabled>{t('nav.more.comingSoon')}</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>

        {/* 第二部分: 项目 */}
        <ProjectList />

        {/* 第三部分: 任务(点击标题可收起/展开; 无 asset.task.read 时不渲染列表) */}
        {canReadTask && (
        <div className={`flex flex-col min-h-0 ${tasksCollapsed ? 'shrink-0' : 'flex-1'}`}>
          <div className="flex items-center justify-between px-2 mb-1 shrink-0">
            <button
              type="button"
              title={tasksCollapsed ? t('nav.sessions.expand') : t('nav.sessions.collapse')}
              onClick={() => setTasksCollapsed((v) => !v)}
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
              {quickNewSessionEnabled && canWriteTask && (
                <button
                  type="button"
                  data-testid="new-session-quick"
                  title={t('nav.sessions.newSession')}
                  aria-label={t('nav.sessions.newSessionAria')}
                  onClick={() => void handleQuickNewSession()}
                  className="flex h-5 w-5 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
              )}
              {activeProject && (
                <button
                  type="button"
                  title={t('nav.sessions.clearFilter')}
                  onClick={() => setActiveProjectId(null)}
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
        )}
          </>
        )}
        </div>
      </SidebarContent>

      {/* 第四部分: 个人信息(点击左下角弹出菜单) */}
      <SidebarFooter className="p-2">
        {/* 管理台返回入口: 回到前台首页, 保留用户菜单 */}
        {isAdminConsole && (
          <button
            type="button"
            title={t('admin.system.panel.backToFront')}
            aria-label={t('admin.system.panel.backToFront')}
            onClick={() => router.push('/')}
            className={ENTRY_BAR_CLASS}
          >
            <span className="flex items-center gap-2 min-w-0">
              <ArrowLeft className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="truncate">{t('admin.system.panel.backToFront')}</span>
            </span>
          </button>
        )}
        <Separator className="mb-2" />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="flex w-full items-center justify-between gap-2 rounded-md p-1.5 transition-colors hover:bg-sidebar-accent outline-none cursor-pointer"
            >
              <div className="flex items-center gap-2 min-w-0">
                <Avatar className="h-8 w-8">
                  {user?.avatar ? (
                    <AvatarImage
                      src={user.avatar}
                      alt={user.username || t('nav.user.fallbackName')}
                    />
                  ) : null}
                  <AvatarFallback>
                    <User className="h-4 w-4" />
                  </AvatarFallback>
                </Avatar>
                <div className="flex flex-col min-w-0 text-left">
                  <span className="text-sm font-medium truncate">
                    {isAuthenticated ? user?.username || t('nav.user.fallbackName') : t('nav.user.signedOut')}
                  </span>
                  <span className="text-xs text-muted-foreground truncate">
                    {isAuthenticated ? user?.phone || '' : t('nav.user.signInHint')}
                  </span>
                </div>
              </div>
              <ChevronUp className="h-4 w-4 shrink-0 text-muted-foreground" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            side="top"
            align="start"
            className="w-(--radix-dropdown-menu-trigger-width) min-w-56"
          >
            {/* 设置入口: 打开双栏设置窗口, 置于系统管理之上 */}
            <DropdownMenuItem
              className="cursor-pointer"
              data-testid="settings-entry"
              onClick={() => setSettingsOpen(true)}
            >
              <Settings />
              {t('settings.entry')}
            </DropdownMenuItem>
            {/* 管理台内不再重复展示系统设置入口 */}
            {canEnterAdmin && !isAdminConsole && (
              <DropdownMenuItem className="cursor-pointer" onClick={() => router.push(adminHome)}>
                <Settings2 />
                {t('nav.menu.systemSettings')}
              </DropdownMenuItem>
            )}
            {/* 外观设置: 与系统设置/登录退出同级的菜单项, 鼠标移入右侧弹出主题与语言子菜单 */}
            <DropdownMenuSub>
              <DropdownMenuSubTrigger className="cursor-pointer">
                <SunMoon />
                {t('nav.menu.appearance')}
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent>
                <ThemeModeMenuItems />
                <DropdownMenuSeparator />
                <LocaleMenuItems />
                <DropdownMenuSeparator />
                <MotionToggle className="cursor-default" />
              </DropdownMenuSubContent>
            </DropdownMenuSub>
            <DropdownMenuSeparator />
            {/* 帮助与更多: 鼠标移入右侧弹出子菜单(项目 GitHub 地址) */}
            <DropdownMenuSub>
              <DropdownMenuSubTrigger className="cursor-pointer">
                <CircleHelp />
                {t('nav.menu.help')}
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent>
                <DropdownMenuItem asChild className="cursor-pointer">
                  <a
                    href="https://github.com/chairc/ThxBro"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <Github />
                    {t('nav.menu.repository')}
                  </a>
                </DropdownMenuItem>
              </DropdownMenuSubContent>
            </DropdownMenuSub>
            <DropdownMenuSeparator />
            {isAuthenticated ? (
              <DropdownMenuItem
                variant="destructive"
                className="cursor-pointer"
                onClick={() => void logout()}
              >
                <LogOut />
                {t('nav.menu.signOut')}
              </DropdownMenuItem>
            ) : (
              <DropdownMenuItem className="cursor-pointer" onClick={() => router.push('/login')}>
                <LogIn />
                {t('nav.menu.signIn')}
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
        <SettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} initialSection={settingsSection} />
      </SidebarFooter>
    </Sidebar>
  )
}
