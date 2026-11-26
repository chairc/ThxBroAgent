'use client'

import {useState, useRef, forwardRef, useImperativeHandle, useEffect, useMemo, useCallback} from 'react'
import {cn, formatFileSize} from '@/lib/utils'
import {ScrollArea, ScrollBar} from '@/components/ui/scroll-area'
import {Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle} from '@/components/ui/item'
import {Avatar, AvatarGroupCount} from '@/components/ui/avatar'
import {ArrowUp, Check, ChevronRight, FileText, FolderUp, Library, Paperclip, Plus, Search, SlidersHorizontal, XCircle, Loader2, Pause, Sparkles} from 'lucide-react'
import {Button} from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {fileApi} from '@/lib/api/file'
import {knowledgeApi} from '@/lib/api/knowledge'
import {sessionApi} from '@/lib/api/session'
import {skillCenterApi, type SkillItem} from '@/lib/api/skill-center'
import {collectFilesFromEntries, DEFAULT_MAX_FILES, type EntryLike} from '@/lib/file-collector'
import {
  approvalModeLabel,
  DEFAULT_SCOPE,
  isDesktopClient,
  isModeSelectable,
  loadScope,
  saveScope,
  toScopePrefs,
  type LocalScopePrefs,
  type LocalScopeState,
} from '@/lib/local-scope'
import {resolveDirAuthWatch} from '@/lib/dir-auth-watch'
import {clearChatDraft, readChatDraft, writeChatDraft} from '@/lib/chat-draft'
import {useUiFeatures} from '@/hooks/use-ui-features'
import type {FileInfo, KnowledgeBase} from '@/lib/api/types'
import {toast} from 'sonner'

export type {LocalScopePrefs}

/** 目录显示名(尾段, 全路径经title提示) */
const dirLabel = (dir: string) => {
  const parts = dir.split(/[\\/]/).filter(Boolean)
  return parts.length >= 2 ? `${parts[parts.length - 1]} (${parts[parts.length - 2]})` : dir
}

/** AE"选择本地文件夹"入口的哨兵值(不作为工作空间取值) */
const PICK_FOLDER_VALUE = '__pick_folder__'

/** 加号菜单技能列表每页条数(滚动到底自动加载下一页) */
const PLUS_SKILL_PAGE_SIZE = 10

type ChatInputProps = Readonly<{
  className?: string
  /** 透传到根容器的内联样式(入场动效延迟等) */
  style?: React.CSSProperties
  onInputValueChange?: (value: string) => void
  onSend?: (message: string, files: FileInfo[], localPrefs?: LocalScopePrefs, skillIds?: string[]) => Promise<void>
  disabled?: boolean
  /** 当前会话 ID，上传附件时会关联到该会话 */
  sessionId?: string | null
  /** 任务是否正在运行中 */
  isRunning?: boolean
  /** 点击暂停按钮的回调 */
  onStop?: () => void
  /** 会话当前挂载的知识库id(空=全部启用库); 仅会话详情页传入以启用挂载选择器 */
  kbIds?: string[]
  /** 运行中回车提示: 队列关闭且存在派活入口时,拦截注定失败的回车并给出替代动作 */
  busyHintEnabled?: boolean
  /** 拦截回车后的提示回调(由会话页负责文案,输入区不硬编码) */
  onBusyHint?: () => void
}>

export interface ChatInputRef {
  setInputText: (text: string) => void
  getInputValue: () => string
  getFiles: () => FileInfo[]
}

export const ChatInput = forwardRef<ChatInputRef, ChatInputProps>(
  ({ className, style, onInputValueChange, onSend, disabled = false, sessionId, isRunning = false, onStop, kbIds, busyHintEnabled = false, onBusyHint }, ref) => {
    const [files, setFiles] = useState<FileInfo[]>([])
  const [uploading, setUploading] = useState(false)
  const [sending, setSending] = useState(false)
  const [inputValue, setInputValue] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  // / 技能选择: 菜单态/候选/已选技能/输入法组合态
  const [skillMenu, setSkillMenu] = useState<{
    open: boolean
    query: string
    start: number
    end: number
    index: number
  }>({ open: false, query: '', start: 0, end: 0, index: 0 })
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
  const fileInputRef = useRef<HTMLInputElement>(null)
  const folderInputRef = useRef<HTMLInputElement>(null)
    const textareaRef = useRef<HTMLTextAreaElement>(null)
    // P1-3: 开关关闭时不出现"运行中发送"入口, 按钮态与现状逐项一致
    const uiFeatures = useUiFeatures()

    // ========== 会话知识库挂载(自由挂载/取消挂载, 空=全部启用库) ==========
    // 挂载范围由父级(会话详情)传入, 本地乐观更新: 保存成功以服务端SSE回推为准,
    // 失败回滚本地值并提示。仅会话详情页(有sessionId且传入kbIds)展示入口。
    const [mountedKbIds, setMountedKbIds] = useState<string[]>(kbIds ?? [])
    const [kbs, setKbs] = useState<KnowledgeBase[]>([])
    const [kbLoading, setKbLoading] = useState(false)
    const [kbSaving, setKbSaving] = useState(false)
    // 按内容(而非数组引用)比较外部权威值: 父级每次渲染可能生成新数组,
    // 引用比较会导致渲染期反复setState形成死循环
    const kbIdsKey = (kbIds ?? []).join(',')
    const prevKbIdsKeyRef = useRef(kbIdsKey)
    if (prevKbIdsKeyRef.current !== kbIdsKey) {
      // 渲染期同步外部权威值(SSE回推/切换会话), 避免effect内setState造成级联渲染
      prevKbIdsKeyRef.current = kbIdsKey
      setMountedKbIds(kbIds ?? [])
    }
    const knowledgeEnabled = Boolean(sessionId && kbIds)

    /** 打开下拉时惰性加载启用中的知识库清单 */
    const loadKbs = async () => {
      if (kbLoading) return
      setKbLoading(true)
      try {
        const data = await knowledgeApi.listKnowledgeBases()
        setKbs((data.knowledge_bases || []).filter((kb) => kb.enabled))
      } catch (e) {
        toast.error(e instanceof Error ? e.message : '知识库列表加载失败')
      } finally {
        setKbLoading(false)
      }
    }

    /** 切换单个知识库挂载状态(立即保存, 失败回滚) */
    const toggleKb = async (kbId: string) => {
      if (!sessionId || kbSaving) return
      const prev = mountedKbIds
      const next = prev.includes(kbId) ? prev.filter((id) => id !== kbId) : [...prev, kbId]
      setMountedKbIds(next)
      setKbSaving(true)
      try {
        await sessionApi.updateKnowledge(sessionId, next)
      } catch (e) {
        setMountedKbIds(prev)
        toast.error(e instanceof Error ? e.message : '会话知识库设置失败')
      } finally {
        setKbSaving(false)
      }
    }

    /** 恢复为全部启用库(清空白名单) */
    const mountAllKbs = async () => {
      if (!sessionId || kbSaving) return
      const prev = mountedKbIds
      setMountedKbIds([])
      setKbSaving(true)
      try {
        await sessionApi.updateKnowledge(sessionId, [])
        toast.success('已恢复为全部启用知识库')
      } catch (e) {
        setMountedKbIds(prev)
        toast.error(e instanceof Error ? e.message : '会话知识库设置失败')
      } finally {
        setKbSaving(false)
      }
    }

    // W2/Y2/Z/AB会话级本地节点作用域: 仅桌面客户端+新建任务页(无sessionId)
    // 渲染——发起会话前确认, 详情页不可见不可改(作用域发起时确定全程延续);
    // 浏览器会话无法响应桌面审批弹窗, 本机作用域对其无意义
    const desktop = isDesktopClient()
    const [nodeDirs, setNodeDirs] = useState<string[]>([])
    const [nodeMode, setNodeMode] = useState('')
    const [scope, setScope] = useState<LocalScopeState>(DEFAULT_SCOPE)
    // P1-4: 首页"一动手就开始"——作用域默认折叠, 展开后才出现双下拉
    const [advancedOpen, setAdvancedOpen] = useState(false)

    // 会话切换/首页挂载时恢复已存选择并探测本地节点(仅客户端);
    // AG事件驱动+轮询兜底: 冷启动时主窗先于连接器注册——壳侧node-online
    // 事件即时触发探测(秒级显示, 免15s等待), 15s轮询仅为离线兜底
    useEffect(() => {
      setScope(loadScope(sessionId))
      if (!desktop) { setNodeDirs([]); setNodeMode(''); return }
      let cancelled = false
      let timer: ReturnType<typeof setInterval> | null = null
      const probe = () => sessionApi.getLocalNode()
        .then((info) => {
          if (cancelled || !info.online) return
          setNodeDirs(info.authorized_dirs || [])
          setNodeMode(info.node_approval_mode || '')
          if (timer) { clearInterval(timer); timer = null }
        })
        .catch(() => { /* 离线/接口异常: 留待下轮重试 */ })
      probe()
      timer = setInterval(probe, 15000)
      const unsubscribe = window.appWeb?.onNodeOnline(() => probe())
      return () => {
        cancelled = true
        if (timer) clearInterval(timer)
        unsubscribe?.()
      }
    }, [sessionId, desktop])

    const updateScope = (patch: Partial<LocalScopeState>) => {
      setScope((prev) => {
        const next = { ...prev, ...patch }
        saveScope(sessionId, next)
        return next
      })
    }

    // AJ: 授权生效观察定时器(ref管理——重复选择仅保留最新一次, 卸载停表
    // 防跨页面空转探测)
    const dirWatchRef = useRef<ReturnType<typeof setInterval> | null>(null)
    const stopDirAuthWatch = () => {
      if (dirWatchRef.current) {
        clearInterval(dirWatchRef.current)
        dirWatchRef.current = null
      }
    }
    useEffect(() => stopDirAuthWatch, [])

    /** AE/AL选择本地文件夹: 系统对话框选目录——已授权直接选定;
     *  未授权则对话框即授权(AL: 用户亲自选定=强授权语义, 免面板二次
     *  确认), 授权热更新后轮询60s自动选定 */
    const pickLocalFolder = async () => {
      // AF: 壳版本无web-preload(0.3.12-)时appWeb缺失, 明确提示而非静默
      if (!window.appWeb?.pickFolder) {
        toast.error('当前桌面客户端版本过旧, 请安装/升级 0.3.13+ 后使用"选择本地文件夹"')
        return
      }
      let picked: string | null = null
      try {
        picked = await window.appWeb.pickFolder()
      } catch {
        toast.error('文件夹选择器打开失败, 请重试')
        return
      }
      if (!picked) return // 用户取消
      const dir: string = picked
      if (nodeDirs.includes(dir)) {
        updateScope({ workspace: dir })
        return
      }
      // AL: 对话框即授权——allowDir缺失(0.3.19-)回落云端请求→面板确认链路
      if (window.appWeb.allowDir) {
        try {
          await window.appWeb.allowDir(dir)
          toast.info('已授权, 正在生效…')
        } catch {
          toast.error('目录授权失败, 请重试')
          return
        }
      } else {
        try {
          const res = await sessionApi.requestLocalNodeDir(dir, sessionId || undefined)
          if (res.requested) {
            toast.info('请在桌面连接器面板确认目录授权…')
          } else {
            toast.info(res.reason || '请求已发送, 请在面板确认')
          }
        } catch (e) {
          toast.error(e instanceof Error ? e.message : '目录授权请求失败')
          return
        }
      }
      // AJ授权生效轮询: 3s间隔, 生效即选定; 超时显式告知(原静默收敛让用户
      // 误以为已选定, 工作空间仍为"全部授权目录"→会话未绑定目录)
      const startedAt = Date.now()
      stopDirAuthWatch()
      dirWatchRef.current = setInterval(async () => {
        try {
          const info = await sessionApi.getLocalNode()
          const outcome = resolveDirAuthWatch({
            online: info.online,
            authorizedDirs: info.authorized_dirs || [],
            dir,
            elapsedMs: Date.now() - startedAt,
          })
          if (outcome === 'granted') {
            stopDirAuthWatch()
            setNodeDirs(info.authorized_dirs || [])
            updateScope({ workspace: dir })
            toast.success('目录已授权并选定为工作空间')
          } else if (outcome === 'timeout') {
            stopDirAuthWatch()
            toast.error('目录授权生效超时: 连接器可能暂时离线, 自动重连后目录即生效; 请稍后重试或在连接器面板查看连接状态')
          }
        } catch { /* 单次探测异常忽略, 由超时兜底收敛 */ }
      }, 3000)
    }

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
    }, [])

    // 打开菜单/搜索词变更时加载首屏(250ms防抖, 避免逐字请求后端)
    useEffect(() => {
      if (!plusMenuOpen) return
      const timer = window.setTimeout(() => {
        void loadPlusSkills(1, skillSubQuery, false)
      }, 250)
      return () => window.clearTimeout(timer)
    }, [plusMenuOpen, skillSubQuery, loadPlusSkills])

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
      if (skillOptionsLoadedRef.current || skillLoading) return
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
      const { start, end } = skillMenu
      const next = `${inputValue.slice(0, start)}${inputValue.slice(end)}`
      setInputValue(next)
      onInputValueChange?.(next)
      if (uiFeatures.session_draft) writeChatDraft(sessionId, next)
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
      setSelectedSkills((prev) => prev.filter((s) => s.skill_id !== skill.skill_id))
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
      setSelectedSkills((prev) =>
        prev.some((s) => s.skill_id === skill.skill_id) ? prev : [...prev, skill],
      )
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

    const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
      const value = e.target.value
      setInputValue(value)
      onInputValueChange?.(value)
      if (uiFeatures.session_draft) writeChatDraft(sessionId, value)
      adjustTextareaHeight()
      updateSkillMenu(value, e.target.selectionStart ?? value.length)
    }

    /** 自适应高度: 内容驱动高度增长, 上限200px超出滚动 */
    const adjustTextareaHeight = () => {
      const el = textareaRef.current
      if (!el) return
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, 200)}px`
    }

    // 值变化时重算高度(外部setInputText/清空等场景)
    useEffect(() => {
      adjustTextareaHeight()
    }, [inputValue])

    const lastDraftSessionRef = useRef<string | null | undefined>(undefined)
    /**
     * 草稿回填: 切换会话时用该会话草稿重置输入框;
     * 首次挂载仅在输入框为空时回填,避免覆盖用户已输入内容。
     */
    useEffect(() => {
      if (!uiFeatures.session_draft) return
      const switched =
        lastDraftSessionRef.current !== undefined && lastDraftSessionRef.current !== sessionId
      lastDraftSessionRef.current = sessionId
      const saved = readChatDraft(sessionId)
      if (switched) {
        setInputValue(saved ?? '')
        return
      }
      setInputValue((cur) => cur || (saved ?? ''))
    }, [sessionId, uiFeatures.session_draft])

    useImperativeHandle(ref, () => ({
      setInputText: (text: string) => {
        setInputValue(text)
        onInputValueChange?.(text)
        if (uiFeatures.session_draft) writeChatDraft(sessionId, text)
        // 聚焦到输入框
        textareaRef.current?.focus()
      },
      getInputValue: () => inputValue,
      getFiles: () => files,
    }))

    const handleFileSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
      const selectedFiles = event.target.files
      if (!selectedFiles || selectedFiles.length === 0) {
        return
      }
      await uploadFiles(Array.from(selectedFiles))
      // 重置input，以便可以重复选择同一文件
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    }

    /** 文件夹选择(webkitdirectory浏览器自动递归展开为文件列表) */
    const handleFolderSelect = async (event: React.ChangeEvent<HTMLInputElement>) => {
      const selectedFiles = event.target.files
      if (!selectedFiles || selectedFiles.length === 0) {
        return
      }
      let list = Array.from(selectedFiles)
      if (list.length > DEFAULT_MAX_FILES) {
        toast.warning(`文件夹共${list.length}个文件, 仅上传前${DEFAULT_MAX_FILES}个`)
        list = list.slice(0, DEFAULT_MAX_FILES)
      }
      await uploadFiles(list)
      if (folderInputRef.current) {
        folderInputRef.current.value = ''
      }
    }

    /** 核心上传逻辑: 接收 File 数组, 上传并更新文件列表(供选择和拖拽复用) */
    const uploadFiles = async (selectedFiles: File[]) => {
      if (selectedFiles.length === 0) return

      setUploading(true)

      try {
        const uploadPromises = selectedFiles.map(async (file) => {
          try {
            const fileInfo = await fileApi.uploadFile({
              file,
              ...(sessionId && { session_id: sessionId }),
            })
            return fileInfo
          } catch (error) {
            const errorMessage = error instanceof Error ? error.message : '上传失败'
            toast.error(`文件「${file.name}」上传失败: ${errorMessage}`)
            return null
          }
        })

        const uploadedFiles = (await Promise.all(uploadPromises)).filter(
          (file): file is FileInfo => file !== null
        )

        if (uploadedFiles.length > 0) {
          setFiles((prev) => [...prev, ...uploadedFiles])
          toast.success(`成功上传 ${uploadedFiles.length} 个文件`)
        }
      } catch {
        toast.error('文件上传过程中发生错误')
      } finally {
        setUploading(false)
      }
    }

    /** 拖拽上传: dragover 阻止默认行为并标记拖拽态 */
    const handleDragOver = (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      if (!isDragging) setIsDragging(true)
    }

    /** 拖拽上传: dragleave 取消拖拽态 */
    const handleDragLeave = (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setIsDragging(false)
    }

    /** 拖拽上传: drop 处理文件/文件夹释放
     *  目录经webkitGetAsEntry递归展开(跳过node_modules等常见垃圾目录);
     *  无entry API的旧环境回退散文件语义 */
    const handleDrop = async (e: React.DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setIsDragging(false)
      if (uploading) return
      const items = Array.from(e.dataTransfer.items ?? [])
      const entries = items
        .map((item) => (typeof item.webkitGetAsEntry === 'function' ? item.webkitGetAsEntry() : null))
        .filter((entry): entry is FileSystemEntry => entry !== null)
      if (entries.length > 0) {
        const { files: collected, truncated, skippedDirs } =
          await collectFilesFromEntries(entries as unknown as EntryLike[])
        if (collected.length === 0) {
          toast.error('未在拖入内容中发现可上传文件')
          return
        }
        if (truncated) {
          toast.warning(`文件数超过${DEFAULT_MAX_FILES}, 仅上传前${DEFAULT_MAX_FILES}个`)
        }
        if (skippedDirs.length > 0) {
          toast.info(`已跳过目录: ${skippedDirs.join(', ')}`)
        }
        await uploadFiles(collected)
        return
      }
      const droppedFiles = e.dataTransfer.files
      if (droppedFiles?.length) {
        await uploadFiles(Array.from(droppedFiles))
      }
    }

    const handleUploadClick = () => {
      fileInputRef.current?.click()
    }

    const handleRemoveFile = (fileId: string) => {
      setFiles((prev) => prev.filter((file) => file.id !== fileId))
    }

    const handleSend = async () => {
      const trimmedMessage = inputValue.trim()

      // 验证消息不为空
      if (!trimmedMessage) {
        toast.error('请输入消息内容')
        textareaRef.current?.focus()
        return
      }

      // 如果提供了 onSend 回调，使用它
      if (onSend) {
        setSending(true)
        try {
          // W2/Z: 会话级作用域仅客户端随消息提交(浏览器上下文不携带,
          // 默认值不携带=节点面板默认行为)
          const prefs = desktop ? toScopePrefs(scope) : {}
          const localPrefs: LocalScopePrefs | undefined =
            prefs.local_approval_mode || prefs.local_workspace_dirs ? prefs : undefined
          const skillIds = selectedSkills.map((s) => s.skill_id)
          await onSend(trimmedMessage, files, localPrefs, skillIds.length ? skillIds : undefined)
          // 发送成功后清空输入框和文件列表
          setInputValue('')
          setFiles([])
          setSelectedSkills([])
          setSkillMenu((prev) => ({ ...prev, open: false }))
          onInputValueChange?.('')
          if (uiFeatures.session_draft) clearChatDraft(sessionId)
        } catch (error) {
          // 错误处理由 onSend 内部处理
          console.error('发送消息失败:', error)
        } finally {
          setSending(false)
        }
      }
    }

    const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      // 中文输入法组合输入期间不触发技能选择/发送(Enter用于确认候选词)
      if (composingRef.current || (e.nativeEvent as KeyboardEvent).isComposing) {
        return
      }
      // / 技能菜单: 上下选择/Enter确认/Esc关闭, 优先于发送
      if (skillMenu.open && filteredSkillOptions.length > 0) {
        if (e.key === 'ArrowDown') {
          e.preventDefault()
          setSkillMenu((prev) => ({ ...prev, index: (prev.index + 1) % filteredSkillOptions.length }))
          return
        }
        if (e.key === 'ArrowUp') {
          e.preventDefault()
          setSkillMenu((prev) => ({
            ...prev,
            index: (prev.index - 1 + filteredSkillOptions.length) % filteredSkillOptions.length,
          }))
          return
        }
        if (e.key === 'Enter' || e.key === 'Tab') {
          e.preventDefault()
          selectSkill(filteredSkillOptions[Math.min(skillMenu.index, filteredSkillOptions.length - 1)])
          return
        }
      }
      if (e.key === 'Escape' && skillMenu.open) {
        e.preventDefault()
        setSkillMenu((prev) => ({ ...prev, open: false }))
        return
      }
      // Enter 发送, Shift+Enter 换行
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault()
        // 运行中且未开队列: 直接发送必然被 SESSION_BUSY 拒绝。
        // 仅在存在替代动作(派活入口)时拦下并指路,否则保持原行为。
        if (isRunning && !uiFeatures.queued_execution && busyHintEnabled) {
          onBusyHint?.()
          return
        }
        handleSend()
      }
    }

    // P1-4 折叠态摘要: 已选目录与权限; 未选时展示服务端默认口径
    const scopeSummary = [
      scope.workspace === 'all' ? '全部授权目录' : dirLabel(scope.workspace),
      scope.mode ? approvalModeLabel(scope.mode) : '默认权限',
    ].join(' · ')

    return (
    <div
      className={cn(
        'flex flex-col bg-card w-full rounded-2xl py-3 border transition-colors',
        isDragging && 'border-border ring-2 ring-ring/50',
        className,
      )}
      style={style}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {/* 顶部的文件列表 */}
      {files.length > 0 && (
        <div className="w-full px-4 mb-1">
          <ScrollArea className="w-full whitespace-nowrap">
            <div className="flex w-max space-x-4 pb-4">
              {files.map((file) => (
                <Item
                  key={file.id}
                  variant="muted"
                  className="p-2 flex-shrink-0 gap-2"
                >
                  {/* 左侧文件图标 */}
                  <ItemMedia>
                    <Avatar className="size-8">
                      <AvatarGroupCount>
                        <FileText/>
                      </AvatarGroupCount>
                    </Avatar>
                  </ItemMedia>
                  {/* 文件信息 */}
                  <ItemContent className="gap-0">
                    <ItemTitle className="text-sm text-foreground">{file.filename}</ItemTitle>
                    <ItemDescription className="text-xs">
                      {file.extension} · {formatFileSize(file.size)}
                    </ItemDescription>
                  </ItemContent>
                  <ItemActions>
                    <Button
                      variant="ghost"
                      size="icon-xs"
                      className="cursor-pointer"
                      onClick={() => handleRemoveFile(file.id)}
                      disabled={uploading}
                    >
                      <XCircle/>
                    </Button>
                  </ItemActions>
                </Item>
              ))}
            </div>
            <ScrollBar orientation="horizontal"/>
          </ScrollArea>
        </div>
      )}
      {/* 已选技能引用 */}
      {selectedSkills.length > 0 && (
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
                className="cursor-pointer text-primary/70 hover:text-primary"
                title="移除本轮技能"
                onClick={() => removeSelectedSkill(skill)}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      {/* 中间输入框 */}
      <div className="relative px-4 mb-3">
        <textarea
          ref={textareaRef}
          rows={1}
          value={inputValue}
          onChange={handleInputChange}
          onKeyDown={handleKeyDown}
          onCompositionStart={() => { composingRef.current = true }}
          onCompositionEnd={(e) => {
            composingRef.current = false
            updateSkillMenu(e.currentTarget.value, e.currentTarget.selectionStart ?? e.currentTarget.value.length)
          }}
          onBlur={() => setSkillMenu((prev) => ({ ...prev, open: false }))}
          placeholder="分配一个任务或提问任何问题...（输入 / 选择技能）"
          className="scrollbar-hide outline-none w-full text-sm resize-none overflow-y-auto min-h-[40px]"
          style={{maxHeight: '200px'}}
          disabled={sending || disabled}
        />
        {skillMenu.open && (
          <div className="absolute bottom-full left-4 right-4 z-20 mb-1 max-h-64 overflow-y-auto rounded-lg border bg-card p-1 shadow-md">
            {skillLoading ? (
              <p className="px-2 py-2 text-xs text-muted-foreground">加载技能…</p>
            ) : filteredSkillOptions.length === 0 ? (
              <p className="px-2 py-2 text-xs text-muted-foreground">没有匹配的技能</p>
            ) : (
              filteredSkillOptions.map((skill, idx) => (
                <button
                  key={skill.skill_id}
                  type="button"
                  onMouseDown={(e) => { e.preventDefault(); selectSkill(skill) }}
                  className={cn(
                    'flex w-full cursor-pointer flex-col items-start rounded-md px-2 py-1.5 text-left',
                    idx === skillMenu.index ? 'bg-accent' : 'hover:bg-accent/60',
                  )}
                >
                  <span className="font-mono text-xs">{skill.name}</span>
                  <span className="line-clamp-1 text-xs text-muted-foreground">{skill.description}</span>
                </button>
              ))
            )}
          </div>
        )}
      </div>
      {/* 底部上传&发送按钮 */}
      <footer className="flex flex-row justify-between w-full px-3">
        {/* 上传按钮 */}
        <div className="flex gap-2">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={handleFileSelect}
            disabled={uploading}
          />
          {/* webkitdirectory为浏览器非标准属性(Chrome/Edge/Electron支持), spread透传绕过TS声明缺失 */}
          <input
            ref={folderInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={handleFolderSelect}
            disabled={uploading}
            {...({ webkitdirectory: '', directory: '' } as React.InputHTMLAttributes<HTMLInputElement>)}
          />
          {/* 加号: 文件/文件夹/技能入口(技能二级列表桌面悬停、移动端点按) */}
          <div
            ref={plusMenuRef}
            className="relative"
            onMouseLeave={closeSkillSubSoon}
          >
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={togglePlusMenu}
              disabled={uploading || disabled}
              title="更多操作"
              aria-haspopup="menu"
              aria-expanded={plusMenuOpen}
            >
              <Plus className={cn('size-4 transition-transform duration-200', plusMenuOpen && 'rotate-45')} />
            </Button>
            {plusMenuOpen && (
              <div
                role="menu"
                aria-label="更多操作"
                className="absolute bottom-full left-0 z-30 mb-2 w-48 rounded-lg border bg-popover p-1 shadow-md"
              >
                <button
                  type="button"
                  role="menuitem"
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
                  onClick={() => {
                    setPlusMenuOpen(false)
                    setSkillSubOpen(false)
                    handleUploadClick()
                  }}
                >
                  <Paperclip className="size-4 text-muted-foreground" />
                  上传文件
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
                  onClick={() => {
                    setPlusMenuOpen(false)
                    setSkillSubOpen(false)
                    folderInputRef.current?.click()
                  }}
                >
                  <FolderUp className="size-4 text-muted-foreground" />
                  上传文件夹
                </button>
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
                    onClick={() => {
                      if (skillSubOpen) setSkillSubOpen(false)
                      else openSkillSub()
                    }}
                  >
                    <Sparkles className="size-4 text-muted-foreground" />
                    技能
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
                          placeholder="搜索技能"
                          className="h-8 w-full rounded-md border border-input bg-background pl-7 pr-2 text-xs outline-none focus-visible:ring-1 focus-visible:ring-ring"
                        />
                      </div>
                      <p className="px-1.5 pb-1 text-[10px] text-muted-foreground">
                        {skillSubQuery.trim() ? '搜索结果' : '全部技能（按名称）'}
                      </p>
                      <div
                        className="max-h-40 overflow-y-auto overscroll-contain md:max-h-56"
                        onScroll={handlePlusSkillScroll}
                      >
                        {plusSkillLoading ? (
                          <p className="px-2 py-2 text-xs text-muted-foreground">加载技能…</p>
                        ) : plusSkills.length === 0 ? (
                          <p className="px-2 py-2 text-xs text-muted-foreground">
                            {skillSubQuery.trim() ? '未找到匹配技能' : '暂无可选技能'}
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
                                  className="flex w-full cursor-pointer flex-col items-start rounded-md px-2 py-1.5 text-left hover:bg-accent"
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
                              <p className="px-2 py-2 text-center text-[10px] text-muted-foreground">加载更多…</p>
                            )}
                            {!plusSkillHasMore && (
                              <p className="px-2 py-1.5 text-center text-[10px] text-muted-foreground">
                                已加载全部 {plusSkillTotal} 个技能
                              </p>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
          <Button
            variant="outline"
            className="rounded-full w-8 h-8 cursor-pointer"
            onClick={handleUploadClick}
            disabled={uploading}
            title="选择文件"
          >
            {uploading ? (
              <Loader2 className="size-4 animate-spin"/>
            ) : (
              <Paperclip/>
            )}
          </Button>
          <Button
            variant="outline"
            className="rounded-full w-8 h-8 cursor-pointer"
            onClick={() => folderInputRef.current?.click()}
            disabled={uploading}
            title="选择文件夹(递归上传全部文件)"
          >
            <FolderUp/>
          </Button>
          {/* 会话知识库挂载: 仅会话详情页展示, 勾选后立即保存到会话白名单 */}
          {knowledgeEnabled && (
            <DropdownMenu onOpenChange={(open) => { if (open) void loadKbs() }}>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  className="rounded-full h-8 px-3 cursor-pointer gap-1.5"
                  disabled={uploading || kbSaving}
                  title="选择本会话可检索的知识库"
                >
                  {kbSaving ? <Loader2 className="size-4 animate-spin"/> : <Library className="size-4"/>}
                  <span className="text-xs">
                    {mountedKbIds.length > 0 ? `知识库 ${mountedKbIds.length}` : '知识库'}
                  </span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-64">
                <DropdownMenuLabel className="text-xs text-muted-foreground">
                  本会话可检索的知识库
                </DropdownMenuLabel>
                <DropdownMenuSeparator/>
                <DropdownMenuItem
                  onClick={() => void mountAllKbs()}
                  disabled={mountedKbIds.length === 0 || kbSaving}
                >
                  恢复全部启用知识库
                </DropdownMenuItem>
                <DropdownMenuSeparator/>
                {kbLoading && (
                  <div className="px-2 py-1.5 text-xs text-muted-foreground">加载中…</div>
                )}
                {!kbLoading && kbs.length === 0 && (
                  <div className="px-2 py-1.5 text-xs text-muted-foreground">暂无启用的知识库</div>
                )}
                {kbs.map((kb) => (
                  <DropdownMenuCheckboxItem
                    key={kb.kb_id}
                    checked={mountedKbIds.includes(kb.kb_id)}
                    // 复选后保持菜单展开, 便于连续挂载多个库
                    onSelect={(e) => e.preventDefault()}
                    onCheckedChange={() => void toggleKb(kb.kb_id)}
                    disabled={kbSaving}
                  >
                    <span className="truncate">{kb.icon || '📘'} {kb.name}</span>
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
          {/* W2/AB会话级本地节点作用域(WorkBuddy式): 仅桌面客户端+新建任务页
              (无sessionId)+节点在线才显示; 详情页作用域发起时已确定不可改 */}
          {desktop && !sessionId && nodeDirs.length > 0 && uiFeatures.quick_start && (
            <Button
              variant="ghost"
              className="h-8 rounded-full px-2.5 cursor-pointer gap-1.5 text-xs text-muted-foreground"
              onClick={() => setAdvancedOpen((open) => !open)}
              aria-expanded={advancedOpen}
              data-testid="chat-advanced-toggle"
              title="展开或收起本机作用域设置"
            >
              <SlidersHorizontal className="size-3.5"/>
              高级
              {!advancedOpen && (
                <span className="max-w-[180px] truncate" data-testid="chat-advanced-summary">
                  {scopeSummary}
                </span>
              )}
            </Button>
          )}
          {desktop && !sessionId && nodeDirs.length > 0
            && (!uiFeatures.quick_start || advancedOpen) && (
            <>
              <select
                value={scope.workspace}
                onChange={(e) => {
                  // AE: "选择本地文件夹"入口不作为取值, 触发系统对话框流程
                  if (e.target.value === PICK_FOLDER_VALUE) {
                    void pickLocalFolder()
                    return
                  }
                  updateScope({ workspace: e.target.value })
                }}
                disabled={uploading}
                title={`本机工作空间: ${scope.workspace === 'all' ? '全部授权目录' : scope.workspace}`}
                className="h-8 rounded-full border border-input bg-background px-2.5 text-xs text-muted-foreground cursor-pointer max-w-[130px] truncate"
              >
                <option value="all">全部授权目录</option>
                {nodeDirs.map((d) => (
                  <option key={d} value={d}>{dirLabel(d)}</option>
                ))}
                <option value={PICK_FOLDER_VALUE}>选择本地文件夹…</option>
              </select>
              <select
                value={scope.mode}
                onChange={(e) => updateScope({ mode: e.target.value })}
                disabled={uploading}
                title={`本机命令默认权限: 默认=跟随连接器面板当前模式(${nodeMode ? approvalModeLabel(nodeMode) : '未知'})`}
                className="h-8 rounded-full border border-input bg-background px-2.5 text-xs text-muted-foreground cursor-pointer"
              >
                {/* 默认项解析面板实际模式, 消除与托盘提示的口径不一致 */}
                <option value="">
                  {nodeMode ? `默认权限（${approvalModeLabel(nodeMode)}）` : '默认权限'}
                </option>
                <option value="auto" disabled={!isModeSelectable('auto', nodeMode)}>自动放行</option>
                <option value="confirm" disabled={!isModeSelectable('confirm', nodeMode)}>逐条审批</option>
                <option value="readonly" disabled={!isModeSelectable('readonly', nodeMode)}>只读</option>
              </select>
            </>
          )}
        </div>
        {/* 发送/暂停按钮 */}
        <div className="flex gap-2">
          {isRunning && uiFeatures.queued_execution && (
            // P1-3: 运行中允许继续发送, 新消息进入会话队列(严格 FIFO)
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={handleSend}
              disabled={sending || disabled || !inputValue.trim()}
              title="发送并排队（当前任务结束后按顺序执行）"
            >
              {sending ? <Loader2 className="size-4 animate-spin"/> : <ArrowUp/>}
            </Button>
          )}
          {isRunning ? (
            // 任务运行中时显示暂停按钮
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={onStop}
              disabled={!onStop}
            >
              <Pause className="size-4" />
            </Button>
          ) : (
            // 任务未运行时显示发送按钮
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={handleSend}
              disabled={sending || disabled || !inputValue.trim()}
            >
              {sending ? (
                <Loader2 className="size-4 animate-spin"/>
              ) : (
                <ArrowUp/>
              )}
            </Button>
          )}
        </div>
      </footer>
    </div>
    )
  }
)

ChatInput.displayName = 'ChatInput'