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
 * 输入区本机作用域控制
 *
 * 封装桌面端本机节点探测、工作空间与默认权限选择的状态及对应控件;
 * 仅桌面客户端展示, 新建任务页可折叠为「高级」, 会话详情页始终展示。
 */
import {useEffect, useRef, useState} from 'react'
import {SlidersHorizontal} from 'lucide-react'
import {toast} from 'sonner'
import {Button} from '@/components/ui/button'
import {Select, SelectContent, SelectItem, SelectTrigger} from '@/components/ui/select'
import {sessionApi} from '@/lib/api/session'
import {resolveDirAuthWatch} from '@/lib/local/dir-auth-watch'
import {
  approvalModeLabel,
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
import {useI18n} from '@/i18n/provider'

/** 目录显示名(尾段, 全路径经title提示) */
const dirLabel = (dir: string) => {
  const parts = dir.split(/[\\/]/).filter(Boolean)
  return parts.length >= 2 ? `${parts[parts.length - 1]} (${parts[parts.length - 2]})` : dir
}

/** AE"选择本地文件夹"入口的哨兵值(不作为工作空间取值) */
const PICK_FOLDER_VALUE = '__pick_folder__'

/** 本机作用域状态与操作 */
export type ChatLocalScopeController = Readonly<{
  /** 是否为桌面客户端(仅桌面端展示作用域控件) */
  desktop: boolean
  /** 本机节点已授权目录 */
  nodeDirs: string[]
  /** 本机节点默认审批模式 */
  nodeMode: string
  /** 当前选择的本机作用域 */
  scope: LocalScopeState
  /** 新建任务页作用域是否展开 */
  advancedOpen: boolean
  /** 折叠态作用域摘要 */
  scopeSummary: string
  /** 切换新建任务页作用域展开态 */
  toggleAdvanced: () => void
  /** 更新本机作用域并持久化 */
  updateScope: (patch: Partial<LocalScopeState>) => void
  /** 选择本地文件夹: 已授权直接选定, 未授权先触发授权并轮询生效 */
  pickLocalFolder: () => Promise<void>
  /** 生成随消息提交的会话级作用域偏好 */
  buildLocalPrefs: () => LocalScopePrefs | undefined
}>

/**
 * 管理会话级本机作用域
 *
 * Args:
 *   sessionId: 当前会话 ID, 为空表示新建任务页
 *   scopePrefs: 父级传入的已生效/预选作用域
 *
 * Returns:
 *   本机作用域状态与操作集合
 */
export function useChatLocalScope(
  sessionId: string | null | undefined,
  scopePrefs: LocalScopePrefs | undefined,
): ChatLocalScopeController {
  const {t} = useI18n()
  // W2/Y2/Z/AB会话级本地节点作用域: 仅桌面客户端渲染——浏览器会话无法
  // 响应桌面审批弹窗, 本机作用域对其无意义; 新建任务页与详情页均可调整,
  // 详情页修改随下一轮消息提交并覆盖会话作用域
  const desktop = isDesktopClient()
  const [nodeDirs, setNodeDirs] = useState<string[]>([])
  const [nodeMode, setNodeMode] = useState('')
  const [scope, setScope] = useState<LocalScopeState>(() => loadScope(sessionId))
  // P1-4: 首页"一动手就开始"——作用域默认折叠, 展开后才出现双下拉
  const [advancedOpen, setAdvancedOpen] = useState(false)
  // 用户是否在本挂载内手动调整过作用域: 调整后不被服务端回填值覆盖
  const scopeTouchedRef = useRef(false)

  // 切换会话/桌面端状态变化时恢复已存选择(渲染期同步,
  // 避免effect内setState造成级联渲染); 非桌面端清空节点信息
  const scopeSessionKey = `${sessionId ?? ''}|${desktop}`
  const [prevScopeSessionKey, setPrevScopeSessionKey] = useState(scopeSessionKey)
  if (prevScopeSessionKey !== scopeSessionKey) {
    setPrevScopeSessionKey(scopeSessionKey)
    setScope(loadScope(sessionId))
    if (!desktop) {
      setNodeDirs([])
      setNodeMode('')
    }
  }

  // 会话切换/首页挂载时重置用户改动标记并探测本地节点(仅客户端);
  // AG事件驱动+轮询兜底: 冷启动时主窗先于连接器注册——壳侧node-online
  // 事件即时触发探测(秒级显示, 免15s等待), 15s轮询仅为离线兜底
  useEffect(() => {
    scopeTouchedRef.current = false
    if (!desktop) return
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

  /**
   * AE/AL选择本地文件夹
   *
   * 系统对话框选目录——已授权直接选定; 未授权则对话框即授权
   * (AL: 用户亲自选定=强授权语义, 免面板二次确认), 授权热更新后轮询60s自动选定
   */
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

  // P1-4 折叠态摘要: 已选目录与权限; 未选时展示服务端默认口径
  const scopeSummary = [
    scope.workspace === 'all' ? t('chat.input.allAuthorizedDirs') : dirLabel(scope.workspace),
    scope.mode ? approvalModeLabel(scope.mode) : t('chat.input.defaultPermission'),
  ].join(' · ')

  const toggleAdvanced = () => setAdvancedOpen((open) => !open)

  const buildLocalPrefs = (): LocalScopePrefs | undefined => {
    if (!desktop) return undefined
    const prefs = toScopePrefs(scope)
    return prefs.local_approval_mode || prefs.local_workspace_dirs ? prefs : undefined
  }

  return {
    desktop,
    nodeDirs,
    nodeMode,
    scope,
    advancedOpen,
    scopeSummary,
    toggleAdvanced,
    updateScope,
    pickLocalFolder,
    buildLocalPrefs,
  }
}

type ChatInputLocalScopeControlsProps = Readonly<{
  /** 本机作用域状态与操作 */
  controller: ChatLocalScopeController
  /** 上传中(禁用工作空间与默认权限下拉) */
  uploading: boolean
  /** 当前会话 ID(为空时展示可折叠高级入口) */
  sessionId?: string | null
  /** 首页快捷启动开关(关闭时新建任务页直接展示作用域下拉) */
  quickStart: boolean
}>

/**
 * 渲染输入区底部本机作用域控件
 *
 * Args:
 *   controller: 本机作用域状态与操作
 *   uploading: 是否正在上传
 *   sessionId: 当前会话 ID
 *   quickStart: 首页快捷启动开关
 *
 * Returns:
 *   本机作用域折叠入口与工作空间/默认权限下拉
 */
export function ChatInputLocalScopeControls({
  controller,
  uploading,
  sessionId,
  quickStart,
}: ChatInputLocalScopeControlsProps) {
  const {t} = useI18n()
  const {
    desktop,
    nodeDirs,
    nodeMode,
    scope,
    advancedOpen,
    scopeSummary,
    toggleAdvanced,
    updateScope,
    pickLocalFolder,
  } = controller

  return (
    <>
      {/* W2/AB会话级本地节点作用域(WorkBuddy式): 仅桌面客户端展示;
          新建任务页可折叠为「高级」, 详情页直接展示并允许中途调整 */}
      {desktop && !sessionId && nodeDirs.length > 0 && quickStart && (
        <Button
          variant="ghost"
          className="h-8 rounded-full px-2.5 cursor-pointer gap-1.5 text-xs text-muted-foreground"
          onClick={toggleAdvanced}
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
        && (sessionId || !quickStart || advancedOpen) && (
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
    </>
  )
}
