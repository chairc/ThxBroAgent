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
import {Select, SelectContent, SelectItem, SelectTrigger} from '@/components/ui/select'
import {fileApi} from '@/lib/api/file'
import {knowledgeApi} from '@/lib/api/knowledge'
import {sessionApi} from '@/lib/api/session'
import {skillCenterApi, type SkillItem} from '@/lib/api/skill-center'
import {collectFilesFromEntries, DEFAULT_MAX_FILES, type EntryLike} from '@/lib/files/file-collector'
import {
  approvalModeLabel,
  DEFAULT_SCOPE,
  fromScopePrefs,
  isDesktopClient,
  isModeSelectable,
  loadScope,
  readStoredScope,
  saveScope,
  toScopePrefs,
  type LocalScopePrefs,
  type LocalScopeState,
} from '@/lib/local/local-scope'
import {resolveDirAuthWatch} from '@/lib/local/dir-auth-watch'
import {clearChatDraft, readChatDraft, writeChatDraft} from '@/lib/chat/chat-draft'
import {useUiFeatures} from '@/hooks/use-ui-features'
import {useShortcutBindings} from '@/hooks/use-shortcut-bindings'
import {useAssetPermission} from '@/hooks/use-asset-permission'
import {comboFromKeyboardEvent} from '@/lib/ui/shortcut-bindings'
import type {ChatSendMode} from '@/lib/ui/chat-flow-prefs'
import {SEND_MESSAGE_ACTION} from '@/lib/ui/shortcuts'
import {useI18n} from '@/i18n/provider'
import type {FileInfo, KnowledgeBase} from '@/lib/api/types'
import {toast} from 'sonner'

/** 资料库"加入对话"待发送附件暂存键 */
const DRIVE_PENDING_ATTACHMENTS_KEY = 'drive_pending_attachments'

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
  /**
   * 当前挂载的知识库id(空=全部启用库)
   *
   * 会话详情页传服务端挂载值; 新建任务页传本地预选值。
   */
  kbIds?: string[]
  /**
   * 会话已生效/发起前预选的本机作用域
   *
   * 详情页用于回填工作空间与默认权限下拉(服务端持久化或首条消息预选值);
   * 新建任务页不传。
   */
  scopePrefs?: LocalScopePrefs
  /**
   * 知识库挂载变更回调(新建任务页使用)
   *
   * 未建会话时挂载结果无处保存, 由父级暂存并在建会话后应用;
   * 传入该回调即视为允许在选择器内挂载知识库。
   */
  onKbIdsChange?: (ids: string[]) => void
  /** 运行中回车提示: 队列关闭且存在派活入口时,拦截注定失败的回车并给出替代动作 */
  busyHintEnabled?: boolean
  /** 拦截回车后的提示回调(由会话页负责文案,输入区不硬编码) */
  onBusyHint?: () => void
  /**
   * 运行中发送方式(本机偏好): 排队 / 立即发送
   *
   * 缺省 `queue` = 改动前行为; `immediate` 时运行中仍可直接发送(由会话页负责打断编排)。
   */
  sendMode?: ChatSendMode
  /**
   * 发送按钮左侧的附加控件槽位
   *
   * 会话详情页在此注入模型选择器；不传时布局与原来一致。
   */
  modelPicker?: React.ReactNode
}>

export interface ChatInputRef {
  setInputText: (text: string) => void
  getInputValue: () => string
  getFiles: () => FileInfo[]
}

export const ChatInput = forwardRef<ChatInputRef, ChatInputProps>(
  ({ className, style, onInputValueChange, onSend, disabled = false, sessionId, isRunning = false, onStop, kbIds, scopePrefs, onKbIdsChange, busyHintEnabled = false, onBusyHint, sendMode = 'queue', modelPicker }, ref) => {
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
    const {t} = useI18n()
    // 任务对话内知识库/技能按资产权限三态门控:
    // 读码控制列表展示与加载, 写码控制挂载/选择等写操作
    const {canRead: canReadKnowledge, canWrite: canWriteKnowledge} = useAssetPermission(
      'asset.library.knowledge.read',
      'asset.library.knowledge.write',
    )
    const {canRead: canReadSkills, canWrite: canWriteSkills} = useAssetPermission(
      'asset.skill.read',
      'asset.skill.write',
    )
    const canSelectSkills = canReadSkills && canWriteSkills
    // 发送快捷键绑定(与 设置 → 快捷键 同源)
    const shortcutBindings = useShortcutBindings()

    // 资料库"加入对话": 读取待发送附件并监听文件库事件, 发送后由既有附件链路处理
    useEffect(() => {
      const append = (file: FileInfo) => {
        setFiles((current) =>
          current.some((item) => item.id === file.id) ? current : [...current, file]
        )
      }
      try {
        const raw = sessionStorage.getItem(DRIVE_PENDING_ATTACHMENTS_KEY)
        if (raw) {
          const pending = JSON.parse(raw) as FileInfo[]
          if (Array.isArray(pending)) pending.forEach(append)
          sessionStorage.removeItem(DRIVE_PENDING_ATTACHMENTS_KEY)
        }
      } catch {
        sessionStorage.removeItem(DRIVE_PENDING_ATTACHMENTS_KEY)
      }
      const handler = (event: Event) => {
        const file = (event as CustomEvent<FileInfo>).detail
        if (file?.id) append(file)
      }
      window.addEventListener('drive:attach', handler)
      return () => window.removeEventListener('drive:attach', handler)
    }, [])

    // ========== 会话知识库挂载(自由挂载/取消挂载, 空=全部启用库) ==========
    // 挂载范围由父级传入, 本地乐观更新: 会话详情页保存成功以服务端SSE回推为准,
    // 失败回滚本地值并提示; 新建任务页(无sessionId)交由父级暂存, 建会话后应用。
    const [mountedKbIds, setMountedKbIds] = useState<string[]>(kbIds ?? [])
    const [kbs, setKbs] = useState<KnowledgeBase[]>([])
    const [kbLoading, setKbLoading] = useState(false)
    const [kbSaving, setKbSaving] = useState(false)
    /** 知识库面板受控开关: 底部按钮与加号菜单两个入口共用同一面板 */
    const [kbMenuOpen, setKbMenuOpen] = useState(false)
    // 按内容(而非数组引用)比较外部权威值: 父级每次渲染可能生成新数组,
    // 引用比较会导致渲染期反复setState形成死循环
    const kbIdsKey = (kbIds ?? []).join(',')
    const prevKbIdsKeyRef = useRef(kbIdsKey)
    if (prevKbIdsKeyRef.current !== kbIdsKey) {
      // 渲染期同步外部权威值(SSE回推/切换会话), 避免effect内setState造成级联渲染
      prevKbIdsKeyRef.current = kbIdsKey
      setMountedKbIds(kbIds ?? [])
    }
    // 会话详情页(有sessionId)或新建任务页(父级可暂存预选)均展示挂载入口；
    // 缺少知识库读码时不展示入口且不发起知识库列表请求
    const knowledgeEnabled = (Boolean(sessionId && kbIds) || Boolean(onKbIdsChange)) && canReadKnowledge

    /** 打开下拉时惰性加载启用中的知识库清单 */
    const loadKbs = async () => {
      if (!canReadKnowledge || kbLoading) return
      setKbLoading(true)
      try {
        const data = await knowledgeApi.listKnowledgeBases()
        setKbs((data.knowledge_bases || []).filter((kb) => kb.enabled))
      } catch (e) {
        toast.error(e instanceof Error ? e.message : t('chat.input.kbListLoadFailed'))
      } finally {
        setKbLoading(false)
      }
    }

    /** 落定挂载结果: 会话内直接保存, 新建任务页交由父级暂存 */
    const persistKbIds = async (next: string[]) => {
      if (!canWriteKnowledge) return
      if (sessionId) await sessionApi.updateKnowledge(sessionId, next)
      else onKbIdsChange?.(next)
    }

    /** 切换单个知识库挂载状态(立即保存, 失败回滚) */
    const toggleKb = async (kbId: string) => {
      if (!canWriteKnowledge || kbSaving) return
      const prev = mountedKbIds
      const next = prev.includes(kbId) ? prev.filter((id) => id !== kbId) : [...prev, kbId]
      setMountedKbIds(next)
      setKbSaving(true)
      try {
        await persistKbIds(next)
      } catch (e) {
        setMountedKbIds(prev)
        toast.error(e instanceof Error ? e.message : t('chat.input.kbUpdateFailed'))
      } finally {
        setKbSaving(false)
      }
    }

    /** 恢复为全部启用库(清空白名单) */
    const mountAllKbs = async () => {
      if (!canWriteKnowledge || kbSaving) return
      const prev = mountedKbIds
      setMountedKbIds([])
      setKbSaving(true)
      try {
        await persistKbIds([])
        toast.success(t('chat.input.kbRestored'))
      } catch (e) {
        setMountedKbIds(prev)
        toast.error(e instanceof Error ? e.message : t('chat.input.kbUpdateFailed'))
      } finally {
        setKbSaving(false)
      }
    }

    // W2/Y2/Z/AB会话级本地节点作用域: 仅桌面客户端渲染——浏览器会话无法
    // 响应桌面审批弹窗, 本机作用域对其无意义; 新建任务页与详情页均可调整,
    // 详情页修改随下一轮消息提交并覆盖会话作用域
    const desktop = isDesktopClient()
    const [nodeDirs, setNodeDirs] = useState<string[]>([])
    const [nodeMode, setNodeMode] = useState('')
    const [scope, setScope] = useState<LocalScopeState>(DEFAULT_SCOPE)
    // P1-4: 首页"一动手就开始"——作用域默认折叠, 展开后才出现双下拉
    const [advancedOpen, setAdvancedOpen] = useState(false)
    // 用户是否在本挂载内手动调整过作用域: 调整后不被服务端回填值覆盖
    const scopeTouchedRef = useRef(false)

    // 会话切换/首页挂载时恢复已存选择并探测本地节点(仅客户端);
    // AG事件驱动+轮询兜底: 冷启动时主窗先于连接器注册——壳侧node-online
    // 事件即时触发探测(秒级显示, 免15s等待), 15s轮询仅为离线兜底
    useEffect(() => {
      scopeTouchedRef.current = false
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

    // 详情页作用域回填: 服务端持久化/首条消息预选值可能晚于挂载到达,
    // 同步到下拉展示(本地已存选择优先); 用户手动调整后不再覆盖
    useEffect(() => {
      if (!sessionId || !scopePrefs || scopeTouchedRef.current) return
      const next = readStoredScope(sessionId) ?? fromScopePrefs(scopePrefs)
      setScope(next)
      saveScope(sessionId, next)
    }, [sessionId, scopePrefs])

    const updateScope = (patch: Partial<LocalScopeState>) => {
      scopeTouchedRef.current = true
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
        toast.error(t('chat.input.desktopOutdatedPickFolder'))
        return
      }
      let picked: string | null = null
      try {
        picked = await window.appWeb.pickFolder()
      } catch {
        toast.error(t('chat.input.folderPickerFailed'))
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
          toast.info(t('chat.input.dirAuthorizedApplying'))
        } catch {
          toast.error(t('chat.input.dirAuthorizeFailed'))
          return
        }
      } else {
        try {
          const res = await sessionApi.requestLocalNodeDir(dir, sessionId || undefined)
          if (res.requested) {
            toast.info(t('chat.input.dirConfirmInPanel'))
          } else {
            toast.info(res.reason || t('chat.input.dirRequestSent'))
          }
        } catch (e) {
          toast.error(e instanceof Error ? e.message : t('chat.input.dirRequestFailed'))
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
            toast.success(t('chat.input.dirAuthorizedAndSelected'))
          } else if (outcome === 'timeout') {
            stopDirAuthWatch()
            toast.error(t('chat.input.dirAuthorizeTimeout'))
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
      if (!canReadSkills) return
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
    }, [canReadSkills])

    // 打开菜单/搜索词变更时加载首屏(250ms防抖, 避免逐字请求后端)
    useEffect(() => {
      if (!plusMenuOpen || !canReadSkills) return
      const timer = window.setTimeout(() => {
        void loadPlusSkills(1, skillSubQuery, false)
      }, 250)
      return () => window.clearTimeout(timer)
    }, [plusMenuOpen, canReadSkills, skillSubQuery, loadPlusSkills])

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
      if (!canReadSkills || skillOptionsLoadedRef.current || skillLoading) return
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
      if (!canReadSkills || !canWriteSkills) {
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
      if (!canReadSkills || !canWriteSkills) return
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
      if (!canWriteSkills) return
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
      if (!canReadSkills || !canWriteSkills) return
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
        toast.warning(t('chat.input.folderFileLimit', { total: list.length, max: DEFAULT_MAX_FILES }))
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
            const errorMessage = error instanceof Error ? error.message : t('chat.input.uploadFailed')
            toast.error(t('chat.input.fileUploadFailed', { name: file.name, reason: errorMessage }))
            return null
          }
        })

        const uploadedFiles = (await Promise.all(uploadPromises)).filter(
          (file): file is FileInfo => file !== null
        )

        if (uploadedFiles.length > 0) {
          setFiles((prev) => [...prev, ...uploadedFiles])
          toast.success(t('chat.input.uploadSuccess', { count: uploadedFiles.length }))
        }
      } catch {
        toast.error(t('chat.input.uploadError'))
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
          toast.error(t('chat.input.noUploadableFiles'))
          return
        }
        if (truncated) {
          toast.warning(t('chat.input.fileLimitExceeded', { max: DEFAULT_MAX_FILES }))
        }
        if (skippedDirs.length > 0) {
          toast.info(t('chat.input.skippedDirs', { dirs: skippedDirs.join(', ') }))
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
        toast.error(t('chat.input.emptyMessage'))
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
          const skillIds = canSelectSkills ? selectedSkills.map((s) => s.skill_id) : []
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
          console.error('Failed to send message:', error)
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
      if (skillMenu.open && canSelectSkills && filteredSkillOptions.length > 0) {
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
      // 发送快捷键: 默认 Enter, 可在 设置 → 快捷键 修改; 未绑定时回车只换行
      const sendCombo = shortcutBindings[SEND_MESSAGE_ACTION]
      if (sendCombo && comboFromKeyboardEvent(e.nativeEvent as KeyboardEvent) === sendCombo) {
        e.preventDefault()
        // 运行中且未开队列(且非「立即发送」): 直接发送必然被 SESSION_BUSY 拒绝。
        // 仅在存在替代动作(派活入口)时拦下并指路,否则保持原行为。
        if (isRunning && sendMode !== 'immediate' && !uiFeatures.queued_execution && busyHintEnabled) {
          onBusyHint?.()
          return
        }
        handleSend()
      }
    }

    // P1-4 折叠态摘要: 已选目录与权限; 未选时展示服务端默认口径
    const scopeSummary = [
      scope.workspace === 'all' ? t('chat.input.allAuthorizedDirs') : dirLabel(scope.workspace),
      scope.mode ? approvalModeLabel(scope.mode) : t('chat.input.defaultPermission'),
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
                className="cursor-pointer text-primary/70 hover:text-primary disabled:cursor-not-allowed disabled:opacity-50"
                title={t('chat.input.removeSkill')}
                disabled={!canWriteSkills}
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
          placeholder={
            canSelectSkills
              ? t('chat.input.placeholder')
              : t('chat.input.placeholderWithoutSkills')
          }
          className="scrollbar-hide outline-none w-full text-sm resize-none overflow-y-auto min-h-[40px]"
          style={{maxHeight: '200px'}}
          disabled={sending || disabled}
        />
        {skillMenu.open && canSelectSkills && (
          <div className="absolute bottom-full left-4 right-4 z-20 mb-1 max-h-64 overflow-y-auto rounded-lg border bg-card p-1 shadow-md">
            {skillLoading ? (
              <p className="px-2 py-2 text-xs text-muted-foreground">{t('chat.input.skillLoading')}</p>
            ) : filteredSkillOptions.length === 0 ? (
              <p className="px-2 py-2 text-xs text-muted-foreground">{t('chat.input.noMatchingSkills')}</p>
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
      {/* 窄屏时允许换行, 避免左侧控件过宽把按钮挤出输入框 */}
      <footer className="flex w-full flex-wrap items-center gap-2 px-3">
        {/* 上传按钮 */}
        <div className="flex min-w-0 flex-wrap items-center gap-2">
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
              title={t('chat.input.moreActions')}
              aria-haspopup="menu"
              aria-expanded={plusMenuOpen}
            >
              <Plus className={cn('size-4 transition-transform duration-200', plusMenuOpen && 'rotate-45')} />
            </Button>
            {plusMenuOpen && (
              <div
                role="menu"
                aria-label={t('chat.input.moreActions')}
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
                  {t('chat.input.uploadFile')}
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
                  {t('chat.input.uploadFolder')}
                </button>
                {canReadSkills && (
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
                      <p className="px-1.5 pb-1 text-[10px] text-muted-foreground">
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
                                  disabled={!canWriteSkills}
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
                              <p className="px-2 py-2 text-center text-[10px] text-muted-foreground">{t('chat.input.loadingMore')}</p>
                            )}
                            {!plusSkillHasMore && (
                              <p className="px-2 py-1.5 text-center text-[10px] text-muted-foreground">
                                {t('chat.input.allSkillsLoaded', { count: plusSkillTotal })}
                              </p>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </div>
                )}
                {/* 知识库入口: 与底部按钮共用选择面板, 此处仅负责打开 */}
                {knowledgeEnabled && (
                  <button
                    type="button"
                    role="menuitem"
                    className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
                    onClick={() => {
                      setPlusMenuOpen(false)
                      setSkillSubOpen(false)
                      setKbMenuOpen(true)
                    }}
                  >
                    <Library className="size-4 text-muted-foreground" />
                    {t('chat.input.kbLabel')}
                    {mountedKbIds.length > 0 && (
                      <span className="ml-auto text-xs text-muted-foreground">{mountedKbIds.length}</span>
                    )}
                  </button>
                )}
              </div>
            )}
          </div>
          <Button
            variant="outline"
            className="rounded-full w-8 h-8 cursor-pointer"
            onClick={handleUploadClick}
            disabled={uploading}
            title={t('chat.input.selectFile')}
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
            title={t('chat.input.selectFolder')}
          >
            <FolderUp/>
          </Button>
          {/* 会话知识库挂载: 仅会话详情页展示, 勾选后立即保存到会话白名单
              未挂载时只显示图标, 已挂载时显示数量; 面板同时供加号菜单入口打开 */}
          {knowledgeEnabled && (
            <DropdownMenu
              open={kbMenuOpen}
              onOpenChange={(open) => {
                setKbMenuOpen(open)
                if (open) void loadKbs()
              }}
            >
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  className={cn(
                    'rounded-full h-8 cursor-pointer',
                    mountedKbIds.length > 0 ? 'gap-1.5 px-3' : 'w-8',
                  )}
                  disabled={uploading || kbSaving}
                  title={t('chat.input.selectKb')}
                >
                  {kbSaving ? <Loader2 className="size-4 animate-spin"/> : <Library className="size-4"/>}
                  {mountedKbIds.length > 0 && (
                    <span className="text-xs">{t('chat.input.kbCount', { count: mountedKbIds.length })}</span>
                  )}
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-64">
                <DropdownMenuLabel className="text-xs text-muted-foreground">
                  {t('chat.input.kbPanelLabel')}
                </DropdownMenuLabel>
                <DropdownMenuSeparator/>
                {canWriteKnowledge && (
                  <>
                    <DropdownMenuItem
                      onClick={() => void mountAllKbs()}
                      disabled={mountedKbIds.length === 0 || kbSaving}
                    >
                      {t('chat.input.kbRestoreAll')}
                    </DropdownMenuItem>
                    <DropdownMenuSeparator/>
                  </>
                )}
                {kbLoading && (
                  <div className="px-2 py-1.5 text-xs text-muted-foreground">{t('chat.input.loadingShort')}</div>
                )}
                {!kbLoading && kbs.length === 0 && (
                  <div className="px-2 py-1.5 text-xs text-muted-foreground">{t('chat.input.noEnabledKb')}</div>
                )}
                {kbs.map((kb) => (
                  <DropdownMenuCheckboxItem
                    key={kb.kb_id}
                    checked={mountedKbIds.includes(kb.kb_id)}
                    // 复选后保持菜单展开, 便于连续挂载多个库
                    onSelect={(e) => e.preventDefault()}
                    onCheckedChange={() => void toggleKb(kb.kb_id)}
                    disabled={kbSaving || !canWriteKnowledge}
                  >
                    <span className="truncate">{kb.icon || '📘'} {kb.name}</span>
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
          {/* W2/AB会话级本地节点作用域(WorkBuddy式): 仅桌面客户端展示;
              新建任务页可折叠为「高级」, 详情页直接展示并允许中途调整 */}
          {desktop && !sessionId && nodeDirs.length > 0 && uiFeatures.quick_start && (
            <Button
              variant="ghost"
              className="h-8 rounded-full px-2.5 cursor-pointer gap-1.5 text-xs text-muted-foreground"
              onClick={() => setAdvancedOpen((open) => !open)}
              aria-expanded={advancedOpen}
              data-testid="chat-advanced-toggle"
              title={t('chat.input.advancedToggleTitle')}
            >
              <SlidersHorizontal className="size-3.5"/>
              {t('chat.input.advanced')}
              {!advancedOpen && (
                <span className="max-w-[180px] truncate" data-testid="chat-advanced-summary">
                  {scopeSummary}
                </span>
              )}
            </Button>
          )}
          {/* 新建任务页: quick_start开启时随「高级」展开; 详情页始终展示 */}
          {desktop && nodeDirs.length > 0
            && (sessionId || !uiFeatures.quick_start || advancedOpen) && (
            <>
              {/* 工作空间: 统一使用 ui/select(圆角弹层), 保持与项目表单下拉一致 */}
              <span
                className="shrink-0"
                title={t('chat.input.workspaceTitle', { workspace: scope.workspace === 'all' ? t('chat.input.allAuthorizedDirs') : scope.workspace })}
              >
                <Select
                  value={scope.workspace}
                  onValueChange={(value) => {
                    // AE: "选择本地文件夹"入口不作为取值, 触发系统对话框流程
                    if (value === PICK_FOLDER_VALUE) {
                      void pickLocalFolder()
                      return
                    }
                    updateScope({ workspace: value })
                  }}
                >
                  <SelectTrigger
                    className="h-8 w-auto max-w-[130px] gap-1 rounded-full px-2.5 py-0 text-xs font-normal text-muted-foreground"
                    disabled={uploading}
                    ariaLabel={t('chat.input.workspaceTitle', { workspace: scope.workspace === 'all' ? t('chat.input.allAuthorizedDirs') : scope.workspace })}
                  >
                    <span className="truncate">
                      {scope.workspace === 'all' ? t('chat.input.allAuthorizedDirs') : dirLabel(scope.workspace)}
                    </span>
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">{t('chat.input.allAuthorizedDirs')}</SelectItem>
                    {nodeDirs.map((d) => (
                      <SelectItem key={d} value={d}>{dirLabel(d)}</SelectItem>
                    ))}
                    <SelectItem value={PICK_FOLDER_VALUE}>{t('chat.input.selectLocalFolder')}</SelectItem>
                  </SelectContent>
                </Select>
              </span>
              {/* 默认权限: 默认项解析面板实际模式, 消除与托盘提示的口径不一致 */}
              <span
                className="shrink-0"
                title={t('chat.input.defaultModeTitle', { mode: nodeMode ? approvalModeLabel(nodeMode) : t('chat.input.unknown') })}
              >
                <Select
                  value={scope.mode}
                  onValueChange={(value) => updateScope({ mode: value })}
                >
                  <SelectTrigger
                    className="h-8 w-auto gap-1 rounded-full px-2.5 py-0 text-xs font-normal text-muted-foreground"
                    disabled={uploading}
                    ariaLabel={t('chat.input.defaultModeTitle', { mode: nodeMode ? approvalModeLabel(nodeMode) : t('chat.input.unknown') })}
                  >
                    <span className="truncate">
                      {scope.mode
                        ? approvalModeLabel(scope.mode)
                        : nodeMode
                          ? t('chat.input.defaultPermissionWithMode', { mode: approvalModeLabel(nodeMode) })
                          : t('chat.input.defaultPermission')}
                    </span>
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="">
                      {nodeMode ? t('chat.input.defaultPermissionWithMode', { mode: approvalModeLabel(nodeMode) }) : t('chat.input.defaultPermission')}
                    </SelectItem>
                    <SelectItem value="auto" disabled={!isModeSelectable('auto', nodeMode)}>{t('common.approval.auto')}</SelectItem>
                    <SelectItem value="confirm" disabled={!isModeSelectable('confirm', nodeMode)}>{t('common.approval.confirm')}</SelectItem>
                    <SelectItem value="readonly" disabled={!isModeSelectable('readonly', nodeMode)}>{t('common.approval.readonly')}</SelectItem>
                  </SelectContent>
                </Select>
              </span>
            </>
          )}
        </div>
        {/* 发送/暂停按钮 */}
        <div className="ml-auto flex shrink-0 items-center gap-2">
          {/* 发送按钮左侧附加控件(会话页注入模型选择器) */}
          {modelPicker && <div className="flex items-center">{modelPicker}</div>}
          {isRunning && (uiFeatures.queued_execution || sendMode === 'immediate') && (
            // 运行中允许继续发送: 排队模式进会话队列(严格 FIFO),
            // 立即发送模式由会话页先停止当前轮再发送本条
            <Button
              variant="outline"
              className="rounded-full w-8 h-8 cursor-pointer"
              onClick={handleSend}
              disabled={sending || disabled || !inputValue.trim()}
              title={
                sendMode === 'immediate'
                  ? t('chat.input.sendImmediateTitle')
                  : t('chat.input.sendAndQueueTitle')
              }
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