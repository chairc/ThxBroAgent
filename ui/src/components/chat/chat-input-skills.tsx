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
 * 输入区技能选择控制
 *
 * 封装 / 技能候选菜单、已选技能气泡以及加号菜单技能列表的分页搜索状态与操作,
 * 并提供对应视图组件; 技能读写码齐备时才允许触发与选择技能。
 */
import {useCallback, useEffect, useMemo, useRef, useState} from 'react'
import {Check, ChevronRight, Search, Sparkles} from 'lucide-react'
import {skillCenterApi, type SkillItem} from '@/lib/api/skill-center'
import {writeChatDraft} from '@/lib/chat/chat-draft'
import {cn} from '@/lib/utils'
import {useI18n} from '@/i18n/provider'

/** 加号菜单技能列表每页条数(滚动到底自动加载下一页) */
const PLUS_SKILL_PAGE_SIZE = 10

/** / 技能候选菜单状态 */
export type SkillMenuState = Readonly<{
  /** 菜单是否展开 */
  open: boolean
  /** 触发查询词 */
  query: string
  /** 触发区间起始下标 */
  start: number
  /** 触发区间结束下标 */
  end: number
  /** 当前高亮候选下标 */
  index: number
}>

/** 输入区技能选择控制器 */
export type ChatInputSkillsController = Readonly<{
  /** 技能读写码齐备时允许选择与提交技能 */
  canSelectSkills: boolean
  /** 输入框占位文案(缺少技能权限时降级) */
  placeholder: string
  /** / 技能候选菜单状态 */
  skillMenu: SkillMenuState
  /** 更新 / 技能候选菜单状态 */
  setSkillMenu: React.Dispatch<React.SetStateAction<SkillMenuState>>
  /** / 技能候选过滤结果(最多8条) */
  filteredSkillOptions: SkillItem[]
  /** / 技能候选加载中 */
  skillLoading: boolean
  /** 已选技能 */
  selectedSkills: SkillItem[]
  /** 输入法组合态标记 */
  composingRef: React.RefObject<boolean>
  /** 输入内容变化时更新 / 技能菜单 */
  updateSkillMenu: (value: string, cursor: number) => void
  /** 选中技能: 移除触发菜单的 "/查询词", 仅以气泡引用本轮技能 */
  selectSkill: (skill: SkillItem) => void
  /** 移除已选技能气泡 */
  removeSelectedSkill: (skill: SkillItem) => void
  /** 关闭 / 技能候选菜单 */
  closeSkillMenu: () => void
  /** 发送成功后清空已选技能并关闭候选菜单 */
  resetAfterSend: () => void
  /** 加号菜单是否展开 */
  plusMenuOpen: boolean
  /** 技能二级面板是否展开 */
  skillSubOpen: boolean
  /** 加号菜单容器引用 */
  plusMenuRef: React.RefObject<HTMLDivElement | null>
  /** 技能二级面板容器引用(用于判断焦点是否仍停留在面板内) */
  skillSubRef: React.RefObject<HTMLDivElement | null>
  /** 加号菜单技能搜索词(为空时展示全部技能) */
  skillSubQuery: string
  /** 更新加号菜单技能搜索词 */
  setSkillSubQuery: (value: string) => void
  /** 加号菜单技能列表 */
  plusSkills: SkillItem[]
  /** 加号菜单技能总数 */
  plusSkillTotal: number
  /** 是否还有下一页(按分页总数判断, 不受单页客户端过滤影响) */
  plusSkillHasMore: boolean
  /** 加号菜单技能首屏加载中 */
  plusSkillLoading: boolean
  /** 加号菜单技能触底加载下一页中 */
  plusSkillLoadingMore: boolean
  /** 切换加号菜单开关(打开时重置技能分页与搜索) */
  togglePlusMenu: () => void
  /** 展开技能二级面板 */
  openSkillSub: () => void
  /** 切换技能二级面板展开态 */
  toggleSkillSub: () => void
  /** 延迟收起技能二级面板 */
  closeSkillSubSoon: () => void
  /** 关闭加号菜单与技能二级面板 */
  closePlusMenu: () => void
  /** 技能列表触底加载下一页 */
  handlePlusSkillScroll: (event: React.UIEvent<HTMLDivElement>) => void
  /** 加号菜单选中技能 */
  addSelectedSkill: (skill: SkillItem) => void
}>

type UseChatInputSkillsArgs = Readonly<{
  /** 技能读码 */
  canRead: boolean
  /** 技能写码 */
  canWrite: boolean
  /** 当前输入内容 */
  inputValue: string
  /** 更新输入内容 */
  setInputValue: (value: string) => void
  /** 输入内容变化回调 */
  onInputValueChange?: (value: string) => void
  /** 当前会话 ID(用于草稿写入) */
  sessionId?: string | null
  /** 会话草稿开关是否开启 */
  sessionDraftEnabled: boolean
  /** 输入框引用(选中技能后聚焦并定位光标) */
  textareaRef: React.RefObject<HTMLTextAreaElement | null>
}>

/**
 * 管理输入区技能选择
 *
 * Args:
 *   canRead: 技能读码
 *   canWrite: 技能写码
 *   inputValue: 当前输入内容
 *   setInputValue: 更新输入内容
 *   onInputValueChange: 输入内容变化回调
 *   sessionId: 当前会话 ID
 *   sessionDraftEnabled: 会话草稿开关是否开启
 *   textareaRef: 输入框引用
 *
 * Returns:
 *   技能选择状态与操作集合
 */
export function useChatInputSkills({
  canRead,
  canWrite,
  inputValue,
  setInputValue,
  onInputValueChange,
  sessionId,
  sessionDraftEnabled,
  textareaRef,
}: UseChatInputSkillsArgs): ChatInputSkillsController {
  const {t} = useI18n()
  const canSelectSkills = canRead && canWrite
  const placeholder = canSelectSkills
    ? t('chat.input.placeholder')
    : t('chat.input.placeholderWithoutSkills')
  // / 技能选择: 菜单态/候选/已选技能/输入法组合态
  const [skillMenu, setSkillMenu] = useState<SkillMenuState>({ open: false, query: '', start: 0, end: 0, index: 0 })
  const [skillOptions, setSkillOptions] = useState<SkillItem[]>([])
  const [skillLoading, setSkillLoading] = useState(false)
  const skillOptionsLoadedRef = useRef(false)
  const [selectedSkills, setSelectedSkills] = useState<SkillItem[]>([])
  // 加号菜单: 文件/文件夹/技能入口; 技能二级列表桌面悬停展开, 移动端点按展开
  const [plusMenuOpen, setPlusMenuOpen] = useState(false)
  const [skillSubOpen, setSkillSubOpen] = useState(false)
  /** 加号菜单技能搜索词(为空时展示全部技能) */
  const [skillSubQuery, setSkillSubQuery] = useState('')
  // 加号菜单技能列表: 后端分页 + 触底懒加载(默认首屏10条)
  const [plusSkills, setPlusSkills] = useState<SkillItem[]>([])
  const [plusSkillPage, setPlusSkillPage] = useState(1)
  const [plusSkillTotal, setPlusSkillTotal] = useState(0)
  const [plusSkillLoading, setPlusSkillLoading] = useState(false)
  const [plusSkillLoadingMore, setPlusSkillLoadingMore] = useState(false)
  const plusSkillRequestRef = useRef(0)
  const plusMenuRef = useRef<HTMLDivElement>(null)
  /** 技能二级面板: 用于判断焦点是否仍停留在面板内(搜索框输入) */
  const skillSubRef = useRef<HTMLDivElement>(null)
  const skillSubCloseTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const composingRef = useRef(false)

  /** / 技能候选过滤(名称/描述匹配, 最多8条) */
  const filteredSkillOptions = useMemo(() => {
    const query = skillMenu.query.toLowerCase()
    return skillOptions
      .filter((s) => !query || s.name.toLowerCase().includes(query) || s.description.toLowerCase().includes(query))
      .slice(0, 8)
  }, [skillMenu.query, skillOptions])

  /**
   * 加号菜单技能列表: 后端分页加载(默认每页10条)
   * - append=false: 重置为首屏(首次打开/搜索变更)
   * - append=true : 触底追加下一页
   * 竞态保护: 只认最新一次请求, 避免快速输入搜索词时旧响应覆盖新结果
   */
  const loadPlusSkills = useCallback(async (page: number, query: string, append: boolean) => {
    if (!canRead) return
    const requestId = ++plusSkillRequestRef.current
    if (append) setPlusSkillLoadingMore(true)
    else setPlusSkillLoading(true)
    try {
      const data = await skillCenterApi.listSkills({
        page,
        page_size: PLUS_SKILL_PAGE_SIZE,
        q: query.trim() || undefined,
        status: 'published',
        sort: 'name',
      })
      if (requestId !== plusSkillRequestRef.current) return
      const items = (data.skills || []).filter((s) => s.enabled)
      setPlusSkills((prev) => {
        if (!append) return items
        const seen = new Set(prev.map((s) => s.skill_id))
        return [...prev, ...items.filter((s) => !seen.has(s.skill_id))]
      })
      setPlusSkillPage(page)
      setPlusSkillTotal(data.total || 0)
    } catch {
      if (requestId !== plusSkillRequestRef.current) return
      if (!append) {
        setPlusSkills([])
        setPlusSkillTotal(0)
      }
    } finally {
      if (requestId === plusSkillRequestRef.current) {
        setPlusSkillLoading(false)
        setPlusSkillLoadingMore(false)
      }
    }
  }, [canRead])

  // 打开菜单/搜索词变更时加载首屏(250ms防抖, 避免逐字请求后端)
  useEffect(() => {
    if (!plusMenuOpen || !canRead) return
    const timer = window.setTimeout(() => {
      void loadPlusSkills(1, skillSubQuery, false)
    }, 250)
    return () => window.clearTimeout(timer)
  }, [plusMenuOpen, canRead, skillSubQuery, loadPlusSkills])

  // 是否还有下一页(按分页总数判断, 不受单页客户端过滤影响)
  const plusSkillHasMore = plusSkillPage * PLUS_SKILL_PAGE_SIZE < plusSkillTotal

  /** 技能列表触底加载下一页(阈值24px, 移动端滚动同样生效) */
  const handlePlusSkillScroll = (event: React.UIEvent<HTMLDivElement>) => {
    const el = event.currentTarget
    if (!plusSkillHasMore || plusSkillLoading || plusSkillLoadingMore) return
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 24) {
      void loadPlusSkills(plusSkillPage + 1, skillSubQuery, true)
    }
  }

  /** 拉取当前用户可访问且已启用的技能(每次挂载仅一次, 选择时无需重复请求) */
  const loadSkillOptions = async () => {
    if (!canRead || skillOptionsLoadedRef.current || skillLoading) return
    setSkillLoading(true)
    try {
      const data = await skillCenterApi.listSkills({ page_size: 100, sort: 'name' })
      setSkillOptions((data.skills || []).filter((s) => s.enabled && s.status === 'published'))
      skillOptionsLoadedRef.current = true
    } catch {
      // 技能列表加载失败不打扰用户, 仅本次不展示菜单候选
      setSkillOptions([])
    } finally {
      setSkillLoading(false)
    }
  }

  /**
   * 识别光标前的 /token。
   * 仅在行首或空白后触发, 避免把 URL/普通文本中的 / 误识别为技能命令。
   */
  const updateSkillMenu = (value: string, cursor: number) => {
    // 无技能读码或写码时不展示/不触发 / 技能选择菜单
    if (!canSelectSkills) {
      setSkillMenu((prev) => (prev.open ? {...prev, open: false} : prev))
      return
    }
    if (composingRef.current) {
      setSkillMenu((prev) => ({ ...prev, open: false }))
      return
    }
    const before = value.slice(0, cursor)
    const match = before.match(/(?:^|\s)\/([a-z0-9-]*)$/)
    if (!match) {
      setSkillMenu((prev) => (prev.open ? { ...prev, open: false } : prev))
      return
    }
    const query = match[1]
    setSkillMenu({
      open: true,
      query,
      start: cursor - query.length - 1,
      end: cursor,
      index: 0,
    })
    void loadSkillOptions()
  }

  /** 选中技能: 移除触发菜单的 "/查询词", 仅以气泡引用本轮技能 */
  const selectSkill = (skill: SkillItem) => {
    if (!canSelectSkills) return
    const { start, end } = skillMenu
    const next = `${inputValue.slice(0, start)}${inputValue.slice(end)}`
    setInputValue(next)
    onInputValueChange?.(next)
    if (sessionDraftEnabled) writeChatDraft(sessionId, next)
    setSelectedSkills((prev) =>
      prev.some((s) => s.skill_id === skill.skill_id) ? prev : [...prev, skill],
    )
    setSkillMenu((prev) => ({ ...prev, open: false }))
    requestAnimationFrame(() => {
      const el = textareaRef.current
      if (el) {
        el.focus()
        el.setSelectionRange(start, start)
      }
    })
  }

  /** 移除已选技能气泡 */
  const removeSelectedSkill = (skill: SkillItem) => {
    if (!canWrite) return
    setSelectedSkills((prev) => prev.filter((s) => s.skill_id !== skill.skill_id))
  }

  /** 关闭 / 技能候选菜单 */
  const closeSkillMenu = () => {
    setSkillMenu((prev) => ({ ...prev, open: false }))
  }

  /** 发送成功后清空已选技能并关闭候选菜单 */
  const resetAfterSend = () => {
    setSelectedSkills([])
    setSkillMenu((prev) => ({ ...prev, open: false }))
  }

  /** 加号菜单开关: 打开时重置技能分页与搜索(首屏由懒加载 effect 拉取) */
  const togglePlusMenu = () => {
    const next = !plusMenuOpen
    setPlusMenuOpen(next)
    if (next) {
      setSkillSubQuery('')
      setPlusSkills([])
      setPlusSkillPage(1)
      setPlusSkillTotal(0)
    } else {
      setSkillSubOpen(false)
    }
  }

  const openSkillSub = () => {
    if (skillSubCloseTimer.current) {
      clearTimeout(skillSubCloseTimer.current)
      skillSubCloseTimer.current = null
    }
    setSkillSubOpen(true)
  }

  /** 切换技能二级面板展开态 */
  const toggleSkillSub = () => {
    if (skillSubOpen) setSkillSubOpen(false)
    else openSkillSub()
  }

  /**
   * 鼠标移出后延迟收起, 容忍触发项与二级面板之间的间隙
   *
   * 若焦点仍在菜单内(典型场景: 正在搜索框输入, 鼠标已移到别处),
   * 不能按悬停状态收起, 否则输入过程中面板会被关掉。
   */
  const closeSkillSubSoon = () => {
    if (skillSubCloseTimer.current) clearTimeout(skillSubCloseTimer.current)
    skillSubCloseTimer.current = setTimeout(() => {
      skillSubCloseTimer.current = null
      if (skillSubRef.current?.contains(document.activeElement)) return
      setSkillSubOpen(false)
    }, 150)
  }

  const addSelectedSkill = (skill: SkillItem) => {
    if (!canSelectSkills) return
    setSelectedSkills((prev) =>
      prev.some((s) => s.skill_id === skill.skill_id) ? prev : [...prev, skill],
    )
    setPlusMenuOpen(false)
    setSkillSubOpen(false)
  }

  /** 关闭加号菜单与技能二级面板 */
  const closePlusMenu = () => {
    setPlusMenuOpen(false)
    setSkillSubOpen(false)
  }

  // 加号菜单: 点击外部/Esc 关闭; 卸载时清理二级列表延时
  useEffect(() => {
    if (!plusMenuOpen) return
    const handlePointerDown = (event: PointerEvent) => {
      if (!plusMenuRef.current?.contains(event.target as Node)) {
        setPlusMenuOpen(false)
        setSkillSubOpen(false)
      }
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setPlusMenuOpen(false)
        setSkillSubOpen(false)
      }
    }
    document.addEventListener('pointerdown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [plusMenuOpen])

  useEffect(() => () => {
    if (skillSubCloseTimer.current) clearTimeout(skillSubCloseTimer.current)
  }, [])

  return {
    canSelectSkills,
    placeholder,
    skillMenu,
    setSkillMenu,
    filteredSkillOptions,
    skillLoading,
    selectedSkills,
    composingRef,
    updateSkillMenu,
    selectSkill,
    removeSelectedSkill,
    closeSkillMenu,
    resetAfterSend,
    plusMenuOpen,
    skillSubOpen,
    plusMenuRef,
    skillSubRef,
    skillSubQuery,
    setSkillSubQuery,
    plusSkills,
    plusSkillTotal,
    plusSkillHasMore,
    plusSkillLoading,
    plusSkillLoadingMore,
    togglePlusMenu,
    openSkillSub,
    toggleSkillSub,
    closeSkillSubSoon,
    closePlusMenu,
    handlePlusSkillScroll,
    addSelectedSkill,
  }
}

type SelectedSkillChipsProps = Readonly<{
  /** 已选技能 */
  selectedSkills: SkillItem[]
  /** 技能写码(控制气泡是否可移除) */
  canWrite: boolean
  /** 移除已选技能 */
  onRemove: (skill: SkillItem) => void
}>

/**
 * 渲染输入区已选技能气泡
 *
 * Args:
 *   selectedSkills: 已选技能
 *   canWrite: 技能写码
 *   onRemove: 移除已选技能回调
 *
 * Returns:
 *   已选技能气泡行(无已选技能时不渲染)
 */
export function SelectedSkillChips({
  selectedSkills,
  canWrite,
  onRemove,
}: SelectedSkillChipsProps) {
  const {t} = useI18n()

  if (selectedSkills.length === 0) return null

  return (
    <div className="w-full px-4 mb-1 flex flex-wrap gap-1.5">
      {selectedSkills.map((skill) => (
        <span
          key={skill.skill_id}
          className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary"
        >
          <Sparkles className="h-3 w-3" />
          {skill.name}
          <button
            type="button"
            className="cursor-pointer text-primary/70 hover:text-primary disabled:cursor-not-allowed disabled:opacity-50"
            title={t('chat.input.removeSkill')}
            disabled={!canWrite}
            onClick={() => onRemove(skill)}
          >
            ×
          </button>
        </span>
      ))}
    </div>
  )
}

type SkillSuggestMenuProps = Readonly<{
  /** / 技能候选菜单状态 */
  menu: SkillMenuState
  /** 是否允许选择技能 */
  enabled: boolean
  /** 候选加载中 */
  loading: boolean
  /** 过滤后的候选列表 */
  options: SkillItem[]
  /** 选中候选 */
  onSelect: (skill: SkillItem) => void
}>

/**
 * 渲染 / 技能候选浮层
 *
 * Args:
 *   menu: 候选菜单状态
 *   enabled: 是否允许选择技能
 *   loading: 候选加载中
 *   options: 过滤后的候选列表
 *   onSelect: 选中候选回调
 *
 * Returns:
 *   技能候选浮层(菜单未展开或无权限时不渲染)
 */
export function SkillSuggestMenu({
  menu,
  enabled,
  loading,
  options,
  onSelect,
}: SkillSuggestMenuProps) {
  const {t} = useI18n()

  if (!menu.open || !enabled) return null

  return (
    <div className="absolute bottom-full left-4 right-4 z-20 mb-1 max-h-64 overflow-y-auto rounded-lg border bg-card p-1 shadow-md">
      {loading ? (
        <p className="px-2 py-2 text-xs text-muted-foreground">{t('chat.input.skillLoading')}</p>
      ) : options.length === 0 ? (
        <p className="px-2 py-2 text-xs text-muted-foreground">{t('chat.input.noMatchingSkills')}</p>
      ) : (
        options.map((skill, idx) => (
          <button
            key={skill.skill_id}
            type="button"
            onMouseDown={(e) => { e.preventDefault(); onSelect(skill) }}
            className={cn(
              'flex w-full cursor-pointer flex-col items-start rounded-md px-2 py-1.5 text-left',
              idx === menu.index ? 'bg-accent' : 'hover:bg-accent/60',
            )}
          >
            <span className="font-mono text-xs">{skill.name}</span>
            <span className="line-clamp-1 text-xs text-muted-foreground">{skill.description}</span>
          </button>
        ))
      )}
    </div>
  )
}

type PlusSkillSubmenuProps = Readonly<{
  /** 技能选择控制器 */
  controller: ChatInputSkillsController
  /** 技能读码(无读码时不渲染技能入口) */
  canRead: boolean
  /** 技能写码(控制候选是否可选) */
  canWrite: boolean
}>

/**
 * 渲染加号菜单中的技能入口与二级列表面板
 *
 * Args:
 *   controller: 技能选择控制器
 *   canRead: 技能读码
 *   canWrite: 技能写码
 *
 * Returns:
 *   技能二级面板入口与其展开后的搜索/分页列表(无读码时不渲染)
 */
export function PlusSkillSubmenu({
  controller,
  canRead,
  canWrite,
}: PlusSkillSubmenuProps) {
  const {t} = useI18n()
  const {
    skillSubOpen,
    skillSubRef,
    skillSubQuery,
    setSkillSubQuery,
    openSkillSub,
    toggleSkillSub,
    closeSkillSubSoon,
    handlePlusSkillScroll,
    plusSkills,
    plusSkillTotal,
    plusSkillHasMore,
    plusSkillLoading,
    plusSkillLoadingMore,
    selectedSkills,
    addSelectedSkill,
  } = controller

  if (!canRead) return null

  return (
    <div
      className="relative"
      onMouseEnter={openSkillSub}
      onMouseLeave={closeSkillSubSoon}
    >
      <button
        type="button"
        role="menuitem"
        aria-haspopup="menu"
        aria-expanded={skillSubOpen}
        className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
        onClick={toggleSkillSub}
      >
        <Sparkles className="size-4 text-muted-foreground" />
        {t('chat.input.skills')}
        <ChevronRight className="ml-auto size-4 text-muted-foreground" />
      </button>
      {skillSubOpen && (
        // 桌面端副菜单贴住"技能"项底部向上展开: 输入区位于页面最下方,
        // 若按 top-0 向下展开会超出视口底部被遮挡
        <div
          ref={skillSubRef}
          className="mt-1 w-full rounded-md border bg-popover p-1 shadow-lg md:absolute md:bottom-0 md:left-full md:ml-1 md:mt-0 md:w-64"
          onMouseEnter={openSkillSub}
          onMouseLeave={closeSkillSubSoon}
        >
          <div className="relative mb-1">
            <Search className="pointer-events-none absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <input
              value={skillSubQuery}
              onChange={(e) => setSkillSubQuery(e.target.value)}
              placeholder={t('chat.input.searchSkills')}
              className="h-8 w-full rounded-md border border-input bg-background pl-7 pr-2 text-xs outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </div>
          <p className="px-1.5 pb-1 text-xs text-muted-foreground">
            {skillSubQuery.trim() ? t('chat.input.searchResults') : t('chat.input.allSkillsByName')}
          </p>
          <div
            className="max-h-40 overflow-y-auto overscroll-contain md:max-h-56"
            onScroll={handlePlusSkillScroll}
          >
            {plusSkillLoading ? (
              <p className="px-2 py-2 text-xs text-muted-foreground">{t('chat.input.skillLoading')}</p>
            ) : plusSkills.length === 0 ? (
              <p className="px-2 py-2 text-xs text-muted-foreground">
                {skillSubQuery.trim() ? t('chat.input.noSkillFound') : t('chat.input.noSkillsAvailable')}
              </p>
            ) : (
              <>
                {plusSkills.map((skill) => {
                  const selected = selectedSkills.some((s) => s.skill_id === skill.skill_id)
                  return (
                    <button
                      key={skill.skill_id}
                      type="button"
                      onClick={() => addSelectedSkill(skill)}
                      disabled={!canWrite}
                      className="flex w-full cursor-pointer flex-col items-start rounded-md px-2 py-1.5 text-left hover:bg-accent disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      <span className="flex w-full items-center gap-2">
                        <span className="truncate font-mono text-xs">{skill.name}</span>
                        {selected && <Check className="ml-auto size-3.5 shrink-0 text-primary" />}
                      </span>
                      <span className="mt-0.5 line-clamp-1 text-xs text-muted-foreground">
                        {skill.description}
                      </span>
                    </button>
                  )
                })}
                {plusSkillLoadingMore && (
                  <p className="px-2 py-2 text-center text-xs text-muted-foreground">{t('chat.input.loadingMore')}</p>
                )}
                {!plusSkillHasMore && (
                  <p className="px-2 py-1.5 text-center text-xs text-muted-foreground">
                    {t('chat.input.allSkillsLoaded', { count: plusSkillTotal })}
                  </p>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
