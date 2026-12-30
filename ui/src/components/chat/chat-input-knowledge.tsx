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
 * 输入区知识库挂载控制
 *
 * 封装会话知识库挂载状态、保存与失败回滚, 以及底部下拉选择面板与加号菜单入口;
 * 读码控制列表展示与加载, 写码控制挂载与恢复等写操作。
 */
import {useState} from 'react'
import {Library, Loader2} from 'lucide-react'
import {toast} from 'sonner'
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
import {knowledgeApi} from '@/lib/api/knowledge'
import {sessionApi} from '@/lib/api/session'
import type {KnowledgeBase} from '@/lib/api/types'
import {cn} from '@/lib/utils'
import {useI18n} from '@/i18n/provider'

/** 知识库挂载控制器 */
export type ChatKnowledgeController = Readonly<{
  /** 是否展示知识库挂载入口(读码齐备且父级提供挂载上下文) */
  enabled: boolean
  /** 是否具备知识库写码 */
  canWrite: boolean
  /** 当前已挂载知识库 id 列表 */
  mountedKbIds: string[]
  /** 启用中的知识库清单 */
  kbs: KnowledgeBase[]
  /** 列表加载中 */
  loading: boolean
  /** 挂载保存中 */
  saving: boolean
  /** 知识库面板受控开关 */
  menuOpen: boolean
  /** 切换知识库面板开关 */
  setMenuOpen: (open: boolean) => void
  /** 打开下拉时惰性加载启用中的知识库清单 */
  loadKbs: () => Promise<void>
  /** 切换单个知识库挂载状态(立即保存, 失败回滚) */
  toggleKb: (kbId: string) => Promise<void>
  /** 恢复为全部启用库(清空白名单) */
  mountAllKbs: () => Promise<void>
}>

type UseChatKnowledgeArgs = Readonly<{
  /** 知识库读码 */
  canRead: boolean
  /** 知识库写码 */
  canWrite: boolean
  /** 当前会话 ID(为空表示新建任务页) */
  sessionId?: string | null
  /** 父级传入的权威挂载列表 */
  kbIds?: string[]
  /** 未建会话时的挂载变更回调 */
  onKbIdsChange?: (ids: string[]) => void
}>

/**
 * 管理会话知识库挂载
 *
 * Args:
 *   canRead: 知识库读码
 *   canWrite: 知识库写码
 *   sessionId: 当前会话 ID
 *   kbIds: 父级传入的权威挂载列表
 *   onKbIdsChange: 未建会话时的挂载变更回调
 *
 * Returns:
 *   知识库挂载状态与操作集合
 */
export function useChatKnowledge({
  canRead,
  canWrite,
  sessionId,
  kbIds,
  onKbIdsChange,
}: UseChatKnowledgeArgs): ChatKnowledgeController {
  const {t} = useI18n()
  // 挂载范围由父级传入, 本地乐观更新: 会话详情页保存成功以服务端SSE回推为准,
  // 失败回滚本地值并提示; 新建任务页(无sessionId)交由父级暂存, 建会话后应用。
  const [mountedKbIds, setMountedKbIds] = useState<string[]>(kbIds ?? [])
  const [kbs, setKbs] = useState<KnowledgeBase[]>([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  // 按内容(而非数组引用)比较外部权威值: 父级每次渲染可能生成新数组,
  // 引用比较会导致渲染期反复setState形成死循环
  const kbIdsKey = (kbIds ?? []).join(',')
  const [prevKbIdsKey, setPrevKbIdsKey] = useState(kbIdsKey)
  if (prevKbIdsKey !== kbIdsKey) {
    // 渲染期同步外部权威值(SSE回推/切换会话), 避免effect内setState造成级联渲染
    setPrevKbIdsKey(kbIdsKey)
    setMountedKbIds(kbIds ?? [])
  }
  // 会话详情页(有sessionId)或新建任务页(父级可暂存预选)均展示挂载入口;
  // 缺少知识库读码时不展示入口且不发起知识库列表请求
  const enabled = (Boolean(sessionId && kbIds) || Boolean(onKbIdsChange)) && canRead

  /** 打开下拉时惰性加载启用中的知识库清单 */
  const loadKbs = async () => {
    if (!canRead || loading) return
    setLoading(true)
    try {
      const data = await knowledgeApi.listKnowledgeBases()
      setKbs((data.knowledge_bases || []).filter((kb) => kb.enabled))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t('chat.input.kbListLoadFailed'))
    } finally {
      setLoading(false)
    }
  }

  /** 落定挂载结果: 会话内直接保存, 新建任务页交由父级暂存 */
  const persistKbIds = async (next: string[]) => {
    if (!canWrite) return
    if (sessionId) await sessionApi.updateKnowledge(sessionId, next)
    else onKbIdsChange?.(next)
  }

  const toggleKb = async (kbId: string) => {
    if (!canWrite || saving) return
    const prev = mountedKbIds
    const next = prev.includes(kbId) ? prev.filter((id) => id !== kbId) : [...prev, kbId]
    setMountedKbIds(next)
    setSaving(true)
    try {
      await persistKbIds(next)
    } catch (e) {
      setMountedKbIds(prev)
      toast.error(e instanceof Error ? e.message : t('chat.input.kbUpdateFailed'))
    } finally {
      setSaving(false)
    }
  }

  const mountAllKbs = async () => {
    if (!canWrite || saving) return
    const prev = mountedKbIds
    setMountedKbIds([])
    setSaving(true)
    try {
      await persistKbIds([])
      toast.success(t('chat.input.kbRestored'))
    } catch (e) {
      setMountedKbIds(prev)
      toast.error(e instanceof Error ? e.message : t('chat.input.kbUpdateFailed'))
    } finally {
      setSaving(false)
    }
  }

  return {
    enabled,
    canWrite,
    mountedKbIds,
    kbs,
    loading,
    saving,
    menuOpen,
    setMenuOpen,
    loadKbs,
    toggleKb,
    mountAllKbs,
  }
}

type ChatInputKnowledgeDropdownProps = Readonly<{
  /** 知识库挂载控制器 */
  controller: ChatKnowledgeController
  /** 上传中(禁用入口) */
  uploading: boolean
}>

/**
 * 渲染输入区底部知识库挂载下拉
 *
 * Args:
 *   controller: 知识库挂载控制器
 *   uploading: 是否正在上传
 *
 * Returns:
 *   知识库挂载面板(缺少读码或不满足挂载上下文时不渲染)
 */
export function ChatInputKnowledgeDropdown({
  controller,
  uploading,
}: ChatInputKnowledgeDropdownProps) {
  const {t} = useI18n()
  const {
    enabled,
    canWrite,
    mountedKbIds,
    kbs,
    loading,
    saving,
    menuOpen,
    setMenuOpen,
    loadKbs,
    toggleKb,
    mountAllKbs,
  } = controller

  if (!enabled) return null

  return (
    <DropdownMenu
      open={menuOpen}
      onOpenChange={(open) => {
        setMenuOpen(open)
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
          disabled={uploading || saving}
          title={t('chat.input.selectKb')}
        >
          {saving ? <Loader2 className="size-4 animate-spin"/> : <Library className="size-4"/>}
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
        {canWrite && (
          <>
            <DropdownMenuItem
              onClick={() => void mountAllKbs()}
              disabled={mountedKbIds.length === 0 || saving}
            >
              {t('chat.input.kbRestoreAll')}
            </DropdownMenuItem>
            <DropdownMenuSeparator/>
          </>
        )}
        {loading && (
          <div className="px-2 py-1.5 text-xs text-muted-foreground">{t('chat.input.loadingShort')}</div>
        )}
        {!loading && kbs.length === 0 && (
          <div className="px-2 py-1.5 text-xs text-muted-foreground">{t('chat.input.noEnabledKb')}</div>
        )}
        {kbs.map((kb) => (
          <DropdownMenuCheckboxItem
            key={kb.kb_id}
            checked={mountedKbIds.includes(kb.kb_id)}
            // 复选后保持菜单展开, 便于连续挂载多个库
            onSelect={(e) => e.preventDefault()}
            onCheckedChange={() => void toggleKb(kb.kb_id)}
            disabled={saving || !canWrite}
          >
            <span className="truncate">{kb.icon || '📘'} {kb.name}</span>
          </DropdownMenuCheckboxItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

type KnowledgePlusMenuItemProps = Readonly<{
  /** 知识库挂载控制器 */
  controller: ChatKnowledgeController
  /** 打开知识库面板(由父级同时关闭加号菜单) */
  onSelect: () => void
}>

/**
 * 渲染加号菜单中的知识库入口
 *
 * Args:
 *   controller: 知识库挂载控制器
 *   onSelect: 点击入口后的回调
 *
 * Returns:
 *   知识库菜单项(缺少读码或不满足挂载上下文时不渲染)
 */
export function KnowledgePlusMenuItem({
  controller,
  onSelect,
}: KnowledgePlusMenuItemProps) {
  const {t} = useI18n()
  const {enabled, mountedKbIds} = controller

  if (!enabled) return null

  return (
    <button
      type="button"
      role="menuitem"
      className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
      onClick={onSelect}
    >
      <Library className="size-4 text-muted-foreground" />
      {t('chat.input.kbLabel')}
      {mountedKbIds.length > 0 && (
        <span className="ml-auto text-xs text-muted-foreground">{mountedKbIds.length}</span>
      )}
    </button>
  )
}
