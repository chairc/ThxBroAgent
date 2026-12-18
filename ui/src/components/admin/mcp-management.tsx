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

import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { Badge } from '@/components/ui/badge'
import { DataPagination } from '@/components/ui/data-pagination'
import { toast } from 'sonner'
import { MoreVertical, Trash2, Plus, Globe, Lock, Search, Wrench, Info } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { adminApi } from '@/lib/api'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { MCPServerHealthPanel } from '@/components/admin/mcp-health-panel'
import { cn } from '@/lib/utils'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { AdminMCPServer, McpToolInfo, MCPTransport } from '@/lib/api/types'

/**
 * MCP服务管理视图
 *
 * 卡片形式展示MCP服务列表,支持:
 * - 搜索过滤(按服务名/平台名/描述/工具名)
 * - 启用/禁用切换
 * - 设置类别(系统/平台) — 需超管权限
 * - 删除服务 — 需超管权限
 *
 * 注: 用户级MCP/A2A权限绑定请在「用户管理」页面操作,
 * 此处不再提供按服务维度的授权管理(用户量大时无法一次加载)。
 */
export function McpManagement({ servers, loading, onRefresh }: { servers: AdminMCPServer[]; loading: boolean; onRefresh: () => Promise<void> }) {
  const { can } = useAuth()
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const canWrite = can('admin.mcp.write')
  const [searchInput, setSearchInput] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [items, setItems] = useState<AdminMCPServer[]>(servers)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [total, setTotal] = useState(servers.length)
  const [localLoading, setLocalLoading] = useState(false)
  const [editDialog, setEditDialog] = useState<{ open: boolean; server: AdminMCPServer | null }>({
    open: false,
    server: null,
  })
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<AdminMCPServer | null>(null)
  const [deleting, setDeleting] = useState(false)
  /** 工具列表懒加载缓存(server_name→{tools, status, error?}) */
  const [toolsCache, setToolsCache] = useState<Record<string, {tools: McpToolInfo[]; status: string; error?: string}>>({})
  /** 正在加载工具列表的服务名集合 */
  const [toolsLoading, setToolsLoading] = useState<Set<string>>(new Set())
  /** 编辑弹窗工具列表预取状态(tools=null时降级多行文本录入) */
  const [editTools, setEditTools] = useState<{ tools: McpToolInfo[] | null; loading: boolean; notice: string | null }>({
    tools: null,
    loading: false,
    notice: null,
  })
  /** 编辑弹窗当前目标服务名(预取回调竞态守卫: 快速切换目标时丢弃过期响应) */
  const editTargetRef = useRef<string | null>(null)
  /** 启停请求在途的服务名集合(防连点发出反向并发请求) */
  const [toggling, setToggling] = useState<Set<string>>(new Set())
  const loadingVisible = loading || localLoading

  /** 后台分页加载 MCP 服务列表 */
  const loadPage = useCallback(async (targetPage: number, targetSize: number, keyword: string) => {
    setLocalLoading(true)
    try {
      const data = await adminApi.listMCPServers({
        page: targetPage,
        page_size: targetSize,
        search: keyword || undefined,
      })
      setItems(data.mcp_servers || [])
      setTotal(data.pagination?.total ?? (data.mcp_servers?.length ?? 0))
      setPage(targetPage)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.actionFailed'))
    } finally {
      setLocalLoading(false)
    }
  }, [t])

  // 搜索防抖: 输入变化后回到第 1 页并按关键字查询
  useEffect(() => {
    const timer = setTimeout(() => {
      const next = searchInput.trim()
      setSearchQuery(next)
      setPage(1)
      void loadPage(1, pageSize, next)
    }, 300)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchInput, pageSize])

  /** 刷新父级共享列表与当前分页列表 */
  const reloadAll = useCallback(async (targetPage = page, targetSize = pageSize) => {
    await onRefresh()
    await loadPage(targetPage, targetSize, searchQuery)
  }, [loadPage, onRefresh, page, pageSize, searchQuery])

  /**
   * 打开新增/编辑弹窗(编辑时预取工具列表作为多选选项)
   *
   * 优先复用列表页toolsCache,未命中时拉取并回写缓存;
   * 获取失败/无工具时降级标签录入(notice提示),不阻塞编辑;
   * 回调按目标服务名守卫,快速切换编辑对象时过期响应不污染当前弹窗。
   */
  const openEditDialog = (server: AdminMCPServer | null) => {
    editTargetRef.current = server?.server_name ?? null
    setEditDialog({ open: true, server })
    if (!server) {
      setEditTools({ tools: null, loading: false, notice: null })
      return
    }
    const cached = toolsCache[server.server_name]
    if (cached?.status === 'ok' && cached.tools.length > 0) {
      setEditTools({ tools: cached.tools, loading: false, notice: null })
      return
    }
    setEditTools({ tools: null, loading: true, notice: null })
    adminApi.getMCPServerTools(server.server_name)
      .then((data) => {
        setToolsCache((prev) => ({
          ...prev,
          [server.server_name]: { tools: data.tools || [], status: data.status || 'ok', error: data.error },
        }))
        if (editTargetRef.current !== server.server_name) return // 弹窗已切换目标,仅回写缓存
        if (data.status === 'ok' && data.tools.length > 0) {
          setEditTools({ tools: data.tools, loading: false, notice: null })
        } else {
          // 不可达/超时/鉴权缺失等统一如实提示(E5:优先透传后端结构化原因),不提供手动添加
          setEditTools({
            tools: null,
            loading: false,
            notice: data.error || t('admin.integrations.mcp.toolsNoticeFallback'),
          })
        }
      })
      .catch(() => {
        if (editTargetRef.current !== server.server_name) return
        setEditTools({
          tools: null,
          loading: false,
          notice: t('admin.integrations.mcp.toolsNoticeFallback'),
        })
      })
  }

  /** 懒加载指定MCP服务的工具列表 */
  const handleFetchTools = async (serverName: string) => {
    setToolsLoading((prev) => new Set(prev).add(serverName))
    try {
      const data = await adminApi.getMCPServerTools(serverName)
      setToolsCache((prev) => ({
        ...prev,
        [serverName]: {tools: data.tools || [], status: data.status || 'ok', error: data.error},
      }))
    } catch {
      toast.error(t('admin.integrations.mcp.toastToolsFailed'))
    } finally {
      setToolsLoading((prev) => {
        const next = new Set(prev)
        next.delete(serverName)
        return next
      })
    }
  }

  const handleToggleEnabled = async (server: AdminMCPServer) => {
    if (toggling.has(server.server_name)) return
    setToggling((prev) => new Set(prev).add(server.server_name))
    try {
      await adminApi.setMCPServerEnabled(server.server_name, !server.enabled)
      toast.success(
        server.enabled
          ? t('admin.integrations.common.toastDisabled', { name: server.server_name })
          : t('admin.integrations.common.toastEnabled', { name: server.server_name }),
      )
      await reloadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.actionFailed'))
    } finally {
      setToggling((prev) => {
        const next = new Set(prev)
        next.delete(server.server_name)
        return next
      })
    }
  }

  const handleSetCategory = async (server: AdminMCPServer, category: 'system' | 'platform') => {
    if (server.category === category) return
    try {
      await adminApi.updateMCPServer(server.server_name, { category })
      toast.success(
        t(
          category === 'system'
            ? 'admin.integrations.mcp.toastCategorySystem'
            : 'admin.integrations.mcp.toastCategoryPlatform',
          { name: server.server_name },
        ),
      )
      await reloadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.actionFailed'))
    }
  }

  /** 点击删除按钮,打开确认弹窗 */
  const handleDelete = (server: AdminMCPServer) => {
    setDeleteTarget(server)
  }

  /** 确认删除(弹窗确认按钮) */
  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await adminApi.deleteMCPServer(deleteTarget.server_name)
      toast.success(t('admin.integrations.common.deleteSuccess'))
      const nextPage = items.length === 1 && page > 1 ? page - 1 : page
      await reloadAll(nextPage)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.deleteFailed'))
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  const renderCategoryBadge = (category: string) => {
    if (category === 'platform') {
      return (
        <Badge variant="secondary" className="bg-warning-50 dark:bg-warning-950/40 text-warning-700 dark:text-warning-300 border-warning-200 dark:border-warning-800">
          <Lock className="h-3 w-3 mr-1" />
          {t('admin.integrations.common.platformBadge')}
        </Badge>
      )
    }
    return (
      <Badge variant="outline" className="bg-success-50 dark:bg-success-950/40 text-success-600 dark:text-success-400 border-success-200 dark:border-success-800">
        <Globe className="h-3 w-3 mr-1" />
        {t('admin.integrations.common.systemBadge')}
      </Badge>
    )
  }

  // 已加载工具名补充过滤(服务名/平台名/描述由后台搜索完成)
  const filteredServers = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    if (!query) return items
    return items.filter((s) =>
      s.server_name.toLowerCase().includes(query) ||
      (s.platform_name || '').toLowerCase().includes(query) ||
      (s.description || '').toLowerCase().includes(query) ||
      (toolsCache[s.server_name]?.tools || []).some((t) => t.name.toLowerCase().includes(query))
    )
  }, [items, searchQuery, toolsCache])

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      {/* 工具栏: 搜索 + 新增 */}
      <div className="flex shrink-0 items-center gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder={t('admin.integrations.mcp.searchPlaceholder')}
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            className="pl-8 h-9"
          />
        </div>
        {canWrite && (
          <Button size="sm" onClick={() => setEditDialog({ open: true, server: null })}>
            <Plus className="h-4 w-4" />
            {t('admin.integrations.common.addService')}
          </Button>
        )}
      </div>

      {/* 列表区: 健康面板、统计与 MCP 列表一起滚动, 分页固定在内容区底部 */}
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pb-1 pr-1">
      {/* per-server健康与延迟(E5排障视图,本副本口径) */}
      <MCPServerHealthPanel />

      {/* 统计信息 */}
      <p className="text-sm text-muted-foreground">
        {loadingVisible
          ? t('common.loading')
          : searchQuery
            ? t('admin.integrations.mcp.countFiltered', {
                count: total,
                total: servers.length,
              })
            : t('admin.integrations.mcp.count', { count: total })}
      </p>
      {!canWrite && (
        <p className="text-xs text-muted-foreground">
          {t('admin.integrations.mcp.readonlyHint')}
        </p>
      )}

      {filteredServers.length === 0 && !loadingVisible ? (
        <div className={cn('text-center py-16 text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          <p>
            {searchQuery
              ? t('admin.integrations.mcp.emptySearch')
              : t('admin.integrations.mcp.empty')}
          </p>
        </div>
      ) : (
        <div className={cn('space-y-2', motionEnabled && 'motion-fade-up')}>
          {filteredServers.map((server, index) => (
            <div
              key={server.server_name}
              className={cn('p-4 rounded-lg border bg-card hover:shadow-sm transition-shadow', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1 min-w-0">
                  {/* 标题行 */}
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-medium text-sm">{server.server_name}</span>
                    {renderCategoryBadge(server.category)}
                    {server.platform_name && (
                      <span className="text-xs text-muted-foreground">
                        {t('admin.integrations.common.platformLabel', { name: server.platform_name })}
                      </span>
                    )}
                    {!server.enabled && (
                      <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground">
                        {t('admin.integrations.common.disabledBadge')}
                      </span>
                    )}
                  </div>
                  {/* 描述 */}
                  {server.description && (
                    <p className="text-xs text-muted-foreground mt-1">{server.description}</p>
                  )}
                  {/* 工具列表(懒加载: 点击"查看工具"后请求) */}
                  {toolsCache[server.server_name] ? (
                    (() => {
                      const cached = toolsCache[server.server_name]
                      if (cached.status === 'ok' && cached.tools.length > 0) {
                        return (
                          <div className={cn('flex flex-wrap gap-1 mt-2', motionEnabled && 'motion-fade-up')}>
                            {cached.tools.slice(0, 8).map((tool, toolIndex) => (
                              <Tooltip key={tool.name}>
                                <TooltipTrigger asChild>
                                  <span
                                    className={cn('text-xs px-1.5 py-0.5 rounded bg-muted/60 text-muted-foreground cursor-default max-w-[240px] truncate', motionEnabled && 'motion-list-item')}
                                    style={
                                      motionEnabled
                                        ? ({ '--motion-index': String(Math.min(toolIndex, 7)) } as CSSProperties)
                                        : undefined
                                    }
                                  >
                                    {tool.name}
                                  </span>
                                </TooltipTrigger>
                                {tool.description && (
                                  <TooltipContent className="max-w-sm text-left whitespace-pre-wrap">
                                    {tool.description}
                                  </TooltipContent>
                                )}
                              </Tooltip>
                            ))}
                            {cached.tools.length > 8 && (
                              <span className="text-xs px-1.5 py-0.5 text-muted-foreground">
                                +{cached.tools.length - 8}
                              </span>
                            )}
                          </div>
                        )
                      }
                      return (
                        <p className="text-xs text-muted-foreground mt-2">
                          {cached.error ||
                            (MCP_TOOLS_STATUS_MESSAGES[cached.status]
                              ? t(MCP_TOOLS_STATUS_MESSAGES[cached.status])
                              : t('admin.integrations.mcp.noTools'))}
                        </p>
                      )
                    })()
                  ) : (
                    <button
                      onClick={() => handleFetchTools(server.server_name)}
                      disabled={toolsLoading.has(server.server_name)}
                      className="flex items-center gap-1 text-xs text-primary hover:underline cursor-pointer mt-2 disabled:opacity-50"
                    >
                      <Wrench className="h-3 w-3" />
                      {toolsLoading.has(server.server_name)
                        ? t('common.loading')
                        : t('admin.integrations.mcp.viewTools')}
                    </button>
                  )}
                </div>

                {/* 操作区 */}
                <div className="flex items-center gap-2 flex-shrink-0">
                  <Switch
                    checked={server.enabled}
                    disabled={!canWrite || toggling.has(server.server_name)}
                    onCheckedChange={() => handleToggleEnabled(server)}
                  />
                  {canWrite && (
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon" className="h-8 w-8 cursor-pointer focus-visible:ring-0">
                        <MoreVertical className="h-4 w-4" />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem
                        onClick={() => openEditDialog(server)}
                        className="cursor-pointer"
                      >
                        {t('admin.integrations.mcp.menuEdit')}
                      </DropdownMenuItem>
                      {server.category === 'system' ? (
                        <DropdownMenuItem
                          onClick={() => handleSetCategory(server, 'platform')}
                          className="cursor-pointer"
                        >
                          {t('admin.integrations.mcp.menuSetPlatform')}
                        </DropdownMenuItem>
                      ) : (
                        <DropdownMenuItem
                          onClick={() => handleSetCategory(server, 'system')}
                          className="cursor-pointer"
                        >
                          {t('admin.integrations.mcp.menuSetSystem')}
                        </DropdownMenuItem>
                      )}
                      <DropdownMenuItem
                        onClick={() => handleDelete(server)}
                        className="cursor-pointer text-destructive"
                      >
                        <Trash2 className="h-4 w-4 mr-2" />
                        {t('common.delete')}
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
      </div>

      <DataPagination
        page={page}
        pageSize={pageSize}
        total={total}
        loading={loadingVisible}
        className="shrink-0"
        onPageChange={(nextPage) => void loadPage(nextPage, pageSize, searchQuery)}
        onPageSizeChange={setPageSize}
      />

      {/* 新增/编辑对话框(key随server与open变化重挂载,表单以props初始值重置) */}
      <McpEditDialog
        key={`${editDialog.server?.server_name ?? 'new'}-${editDialog.open}`}
        open={editDialog.open}
        onOpenChange={(open) => setEditDialog({ open, server: editDialog.server })}
        editingServer={editDialog.server}
        serverTools={editTools.tools}
        toolsLoading={editTools.loading}
        toolsNotice={editTools.notice}
        onSuccess={async (serverName) => {
          // 1.失效该服务的工具探测缓存(url/transport变更后可达性可能改变,
          //   旧失败/空结果若不失效,列表行工具状态停留在保存前状态)
          setToolsCache((prev) => {
            if (!(serverName in prev)) return prev
            const next = { ...prev }
            delete next[serverName]
            return next
          })
          // 2.刷新服务基础列表与当前分页
          await reloadAll()
          // 3.自动重探工具列表,保存后立即呈现最新可用状态
          handleFetchTools(serverName)
        }}
      />

      {/* 删除确认弹窗 */}
      <Dialog open={deleteTarget !== null} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle className="text-lg font-semibold">{t('common.confirmDelete')}</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
              {t('admin.integrations.mcp.deleteConfirm', {
                name: deleteTarget?.server_name ?? '',
              })}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              className="cursor-pointer"
              onClick={() => setDeleteTarget(null)}
              disabled={deleting}
            >
              {t('common.cancel')}
            </Button>
            <Button
              className="cursor-pointer"
              onClick={confirmDelete}
              disabled={deleting}
            >
              {deleting ? t('admin.integrations.common.deleting') : t('common.confirmDelete')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

// ==================== MCP 新增/编辑对话框 ====================

/**
 * 按工具列表过滤白名单(仅保留MCP服务实际提供的工具)
 *
 * 多选模式选项与提交值均以此为约束: 不在服务工具列表中的配置值被移除。
 * tools为null(服务不可达,仅展示已配置项)时原样返回,避免探测失败清空已有配置。
 * 导出供单元测试使用。
 */
export function filterWhitelistByTools(whitelist: string[], tools: McpToolInfo[] | null): string[] {
  if (tools === null) return whitelist
  const toolSet = new Set(tools.map((t) => t.name))
  return whitelist.filter((name) => toolSet.has(name))
}

/**
 * 白名单推荐类别
 *
 * polling: 状态轮询类查询(导出任务状态等)——负向提示,两个白名单都不应包含,
 *          冻结轮询结果会导致导出流程卡死(会话jxc配置事故实证)
 */
export type WhitelistKind = 'cacheable' | 'idempotent' | 'polling'

/** 轮询类识别: 名字以任务状态查询语义结尾,或描述含轮询/任务状态关键词 */
const POLLING_NAME_RE = /(DownloadTask|TaskStatus|PollStatus)$/i
const POLLING_DESC_RE = /任务状态|轮询/
/** 幂等去重推荐: 导出(名字任意位置,覆盖post_ai_export_*Detail等词中形态)/提交/发送/创建/下载结尾 */
const IDEMPOTENT_ANYWHERE_RE = /export/i
const IDEMPOTENT_RECOMMEND_RE = /(Submit|Send|Create|Download)$/i
/** 可缓存推荐: 列表/详情/查询类读操作工具(名尾后缀) */
const CACHEABLE_RECOMMEND_RE = /(List|Detail|Query|Search|Info|Page)$/i
/** 描述含查询类关键词(读操作语义,优先于写类词,处理"查询导出任务列表"等混合语义) */
const CACHEABLE_DESC_RE = /查询|列表|获取|搜索|分页|详情|查找|统计/
/** 描述含异步任务发起类关键词(写操作语义) */
const IDEMPOTENT_DESC_RE = /导出|发起|提交|生成|发送|创建/

/**
 * 按工具名与中文描述推断白名单推荐类别(展示层启发式,不落库)
 *
 * 推断顺序: 轮询类识别(负向,优先级最高——轮询工具误入白名单危害最大)
 * → 名字含export(任意位置,jxc的post_ai_export_*Detail等词中形态) → 名字语义
 * 后缀(*Submit/*List等) → 描述查询类关键词(读优先,覆盖"查询导出任务列表"混合
 * 语义) → 描述任务发起类关键词。
 * 仅影响前端视觉提示(行变色+徽章),不改变提交语义。
 * 导出供单元测试使用。
 */
export function getWhitelistRecommendation(
  toolName: string,
  description?: string,
): WhitelistKind | null {
  if (POLLING_NAME_RE.test(toolName)) return 'polling'
  if (description && POLLING_DESC_RE.test(description)) return 'polling'
  if (IDEMPOTENT_ANYWHERE_RE.test(toolName)) return 'idempotent'
  if (IDEMPOTENT_RECOMMEND_RE.test(toolName)) return 'idempotent'
  if (CACHEABLE_RECOMMEND_RE.test(toolName)) return 'cacheable'
  if (description) {
    if (CACHEABLE_DESC_RE.test(description)) return 'cacheable'
    if (IDEMPOTENT_DESC_RE.test(description)) return 'idempotent'
  }
  return null
}

/** 工具列表获取状态提示键(与后端get_mcp_server_tools返回status对齐) */
const MCP_TOOLS_STATUS_MESSAGES: Record<string, MessageKey> = {
  ok: 'admin.integrations.mcp.status.ok',
  timeout: 'admin.integrations.mcp.status.timeout',
  error: 'admin.integrations.mcp.status.error',
  auth_required: 'admin.integrations.mcp.status.authRequired',
  unreachable: 'admin.integrations.mcp.status.unreachable',
  handshake_failed: 'admin.integrations.mcp.status.handshakeFailed',
  zero_tools: 'admin.integrations.mcp.status.zeroTools',
}

type McpEditDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  editingServer: AdminMCPServer | null
  /** 保存成功回调(携带服务名,供父层失效工具缓存并自动重探) */
  onSuccess: (serverName: string) => Promise<void>
  /** 预取的工具列表(来自tools接口,null=不可用时降级标签录入) */
  serverTools: McpToolInfo[] | null
  toolsLoading: boolean
  /** 工具列表不可用提示(降级标签录入时展示) */
  toolsNotice: string | null
}>

type ToolWhitelistFieldProps = Readonly<{
  label: string
  description: string
  value: string[]
  onChange: (next: string[]) => void
  /** 可选工具列表(来自tools接口,null=不可用时仅展示已配置项) */
  tools: McpToolInfo[] | null
  /** 白名单类别(用于推荐匹配: 推荐工具行变色+徽章提示) */
  kind: WhitelistKind
  loading?: boolean
}>

/**
 * 白名单卡片行样式(选中态主色/推荐态天蓝/默认悬浮)
 *
 * 多选与降级两种模式共用同一渲染路径,保证交互形态完全一致。
 */
function whitelistCardClass(selected: boolean, recommended: boolean): string {
  return `flex items-center justify-between gap-2 p-2 rounded-md border transition-colors cursor-pointer ${
    selected
      ? 'bg-primary/5 border-primary/30'
      : recommended
        ? 'bg-info-50/70 dark:bg-info-950/40 border-info-200 dark:border-info-800 hover:bg-info-100/70 dark:hover:bg-info-900/40'
        : 'hover:bg-muted/30'
  }`
}

/**
 * 工具白名单编辑字段: 统一Switch行卡片交互
 *
 * 多选模式(工具列表可用): 卡片为服务实际工具全集,开关即勾选/取消,
 * 推荐工具以主题色行高亮+徽章提示。
 * 降级模式(服务超时/不可达): 卡片仅为已有配置项(选中态,关掉即移除),
 * 不提供手动添加——工具全集以服务实际探测为准,不可达即如实提示。
 * 两种模式共用同一卡片渲染路径,交互与视觉完全统一;
 * 工具详情通过卡片尾部info按钮点击展开(卡片下方内联显示),替代悬浮Tooltip。
 */
function ToolWhitelistField({
  label,
  description,
  value,
  onChange,
  tools,
  kind,
  loading,
}: ToolWhitelistFieldProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  /** 详情展开的工具名集合(info按钮点击切换) */
  const [expanded, setExpanded] = useState<Set<string>>(new Set())

  /** 卡片数据源: 多选模式=服务工具全集,降级模式=已有配置项 */
  const items = useMemo(
    () =>
      tools
        ? tools.map((t) => ({ name: t.name, description: t.description }))
        : value.map((name) => ({ name, description: '' })),
    [tools, value],
  )
  const selectedCount = useMemo(
    () => items.reduce((count, item) => count + (value.includes(item.name) ? 1 : 0), 0),
    [items, value],
  )

  const toggle = (tool: string) => {
    onChange(value.includes(tool) ? value.filter((t) => t !== tool) : [...value, tool])
  }

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <Label>{label}</Label>
        {tools ? (
          <span className="text-xs text-muted-foreground">
            {t('admin.integrations.mcp.whitelist.selected', {
              selected: selectedCount,
              total: items.length,
            })}
          </span>
        ) : (
          <span className="text-xs text-muted-foreground">
            {t('admin.integrations.mcp.whitelist.configured', { count: value.length })}
          </span>
        )}
      </div>
      {loading ? (
        <div className="h-28 flex items-center justify-center rounded-md border border-dashed text-xs text-muted-foreground">
          {t('admin.integrations.mcp.whitelist.loading')}
        </div>
      ) : items.length === 0 ? (
        <div className="h-20 flex items-center justify-center rounded-md border border-dashed text-xs text-muted-foreground">
          {t('admin.integrations.mcp.whitelist.empty')}
        </div>
      ) : (
        <div className={cn('max-h-56 space-y-1 overflow-y-auto', motionEnabled && 'motion-fade-up')}>
          {items.map(({ name, description }, index) => {
            const isSelected = value.includes(name)
            const recommendation = getWhitelistRecommendation(name, description)
            const isRecommended = !isSelected && recommendation === kind
            const isPolling = !isSelected && recommendation === 'polling'
            const isExpanded = expanded.has(name)
            return (
              <div
                key={name}
                className={cn(motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <div
                  className={whitelistCardClass(isSelected, isRecommended)}
                  onClick={() => toggle(name)}
                >
                  <div className="min-w-0 flex-1 flex items-center gap-1.5">
                    <span className="text-xs font-mono truncate">{name}</span>
                    {isRecommended && (
                      <Badge
                        variant="outline"
                        className="bg-info-100/80 dark:bg-info-950/40 text-info-700 dark:text-info-300 border-info-300 dark:border-info-800 px-1 py-0 text-xs flex-shrink-0"
                      >
                        {t('admin.integrations.mcp.whitelist.recommended')}
                      </Badge>
                    )}
                    {isPolling && (
                      <Badge
                        variant="outline"
                        className="bg-warning-100/80 dark:bg-warning-950/40 text-warning-700 dark:text-warning-300 border-warning-300 dark:border-warning-800 px-1 py-0 text-xs flex-shrink-0"
                      >
                        {t('admin.integrations.mcp.whitelist.polling')}
                      </Badge>
                    )}
                  </div>
                  {description && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className={`size-6 flex-shrink-0 ${isExpanded ? 'text-primary' : 'text-muted-foreground'}`}
                      onClick={(e) => {
                        e.stopPropagation()
                        setExpanded((prev) => {
                          const next = new Set(prev)
                          if (next.has(name)) {
                            next.delete(name)
                          } else {
                            next.add(name)
                          }
                          return next
                        })
                      }}
                      aria-label={t('admin.integrations.mcp.whitelist.detailAria', { name })}
                    >
                      <Info className="size-3.5" />
                    </Button>
                  )}
                  <Switch
                    checked={isSelected}
                    onCheckedChange={() => toggle(name)}
                    onClick={(e) => e.stopPropagation()}
                  />
                </div>
                {isExpanded && description && (
                  <div className="mx-1 mb-1 rounded-md border bg-muted/30 px-2 py-1.5 text-xs text-muted-foreground whitespace-pre-wrap break-all">
                    {description}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
      <p className="text-xs text-muted-foreground">{description}</p>
    </div>
  )
}

/**
 * MCP新增/编辑对话框
 *
 * 组件由父级以key(server_name+open)控制重挂载,表单字段用useState惰性初始化回显,
 * 避免effect内同步setState(react-hooks/set-state-in-effect)。
 */
function McpEditDialog({ open, onOpenChange, editingServer, onSuccess, serverTools, toolsLoading, toolsNotice }: McpEditDialogProps) {
  const { t } = useI18n()
  const [serverName, setServerName] = useState(editingServer?.server_name || '')
  const [url, setUrl] = useState(editingServer?.url || '')
  /** 传输协议: streamable_http(默认,如/mcp端点) | sse(/sse端点,如腾讯地图) */
  const [transport, setTransport] = useState<MCPTransport>(
    editingServer?.transport === 'sse' ? 'sse' : 'streamable_http'
  )
  const [description, setDescription] = useState(editingServer?.description || '')
  const [category, setCategory] = useState<'system' | 'platform'>(editingServer?.category || 'system')
  const [platformName, setPlatformName] = useState(editingServer?.platform_name || '')
  const [enabled, setEnabled] = useState(editingServer?.enabled ?? true)
  /** 可缓存工具白名单(bare tool name数组) */
  const [cacheableTools, setCacheableTools] = useState<string[]>(editingServer?.cacheable_tools || [])
  /** 幂等去重工具白名单(bare tool name数组) */
  const [idempotentTools, setIdempotentTools] = useState<string[]>(editingServer?.idempotent_tools || [])
  /** 调用稳定性: 超时(秒,空串=平台默认) */
  const [invokeTimeout, setInvokeTimeout] = useState<string>(
    editingServer?.invoke_timeout != null ? String(editingServer.invoke_timeout) : ''
  )
  /** 调用稳定性: 并发上限(空串=平台默认) */
  const [maxConcurrency, setMaxConcurrency] = useState<string>(
    editingServer?.max_concurrency != null ? String(editingServer.max_concurrency) : ''
  )
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async () => {
    if (!serverName.trim()) {
      toast.error(t('admin.integrations.mcp.form.nameRequired'))
      return
    }
    // 服务名拼入LLM工具名(mcp_{name}_{tool}),仅允许ASCII标识字符,
    // 中文等非法字符会被LLM API拒绝(Invalid function name)导致会话异常
    if (!/^[a-zA-Z0-9_-]+$/.test(serverName.trim())) {
      toast.error(t('admin.integrations.mcp.form.nameInvalid'))
      return
    }
    if (!url.trim()) {
      toast.error(t('admin.integrations.mcp.form.urlRequired'))
      return
    }
    if (category === 'platform' && !platformName.trim()) {
      toast.error(t('admin.integrations.mcp.form.platformNameRequired'))
      return
    }

    setSubmitting(true)
    try {
      // 多选模式(工具列表可用)下仅提交服务实际提供的工具,列表外的存量配置值被移除
      const finalCacheable = filterWhitelistByTools(cacheableTools, serverTools)
      const finalIdempotent = filterWhitelistByTools(idempotentTools, serverTools)
      // 调用稳定性: 空串→null(平台默认),非法/越界输入直接拒绝
      const parsedTimeout = invokeTimeout.trim() === '' ? null : Number(invokeTimeout)
      const parsedConcurrency = maxConcurrency.trim() === '' ? null : Number(maxConcurrency)
      if (parsedTimeout !== null && (!Number.isInteger(parsedTimeout) || parsedTimeout < 1 || parsedTimeout > 3600)) {
        toast.error(t('admin.integrations.mcp.form.timeoutInvalid'))
        return
      }
      if (parsedConcurrency !== null && (!Number.isInteger(parsedConcurrency) || parsedConcurrency < 1 || parsedConcurrency > 64)) {
        toast.error(t('admin.integrations.mcp.form.concurrencyInvalid'))
        return
      }
      // B模式标准: 鉴权字段不在表单暴露,后端按分类派生(platform→user_api_key,system→none)
      if (editingServer) {
        await adminApi.updateMCPServer(editingServer.server_name, {
          url,
          transport,
          description,
          category,
          platform_name: category === 'platform' ? platformName : undefined,
          enabled,
          cacheable_tools: finalCacheable,
          idempotent_tools: finalIdempotent,
          invoke_timeout: parsedTimeout,
          max_concurrency: parsedConcurrency,
        })
        toast.success(t('admin.integrations.common.updateSuccess'))
      } else {
        await adminApi.createMCPServer({
          server_name: serverName,
          transport,
          url,
          description,
          category,
          platform_name: category === 'platform' ? platformName : undefined,
          enabled,
          cacheable_tools: finalCacheable,
          idempotent_tools: finalIdempotent,
          invoke_timeout: parsedTimeout,
          max_concurrency: parsedConcurrency,
        })
        toast.success(t('admin.integrations.common.createSuccess'))
      }
      onSuccess(serverName.trim())
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.actionFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {editingServer
              ? t('admin.integrations.mcp.editTitle')
              : t('admin.integrations.mcp.createTitle')}
          </DialogTitle>
          <DialogDescription>
            {t('admin.integrations.mcp.dialogDescription')}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label>{t('admin.integrations.mcp.form.nameLabel')}</Label>
            <Input
              value={serverName}
              onChange={(e) => setServerName(e.target.value)}
              placeholder={t('admin.integrations.mcp.form.namePlaceholder')}
              disabled={!!editingServer}
            />
          </div>
          <div className="space-y-1.5">
            <Label>{t('admin.integrations.mcp.form.urlLabel')}</Label>
            <Input
              value={url}
              onChange={(e) => {
                const value = e.target.value
                setUrl(value)
                // 粘贴/sse端点时自动切换SSE传输(如腾讯地图mcp.map.qq.com/sse),
                // 协议不匹配会导致连接失败无可用工具;仍可手动改回
                if (/\/sse(\?|$)/.test(value)) {
                  setTransport('sse')
                }
              }}
              placeholder={t('admin.integrations.mcp.form.urlPlaceholder')}
            />
          </div>
          <div className="flex items-center gap-4">
            <Label>{t('admin.integrations.mcp.form.transportLabel')}</Label>
            <div className="flex gap-2">
              <Button
                variant={transport === 'streamable_http' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setTransport('streamable_http')}
                className="cursor-pointer"
              >
                Streamable HTTP
              </Button>
              <Button
                variant={transport === 'sse' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setTransport('sse')}
                className="cursor-pointer"
              >
                SSE
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              {url.includes('/sse')
                ? t('admin.integrations.mcp.form.transportSseHint')
                : t('admin.integrations.mcp.form.transportHttpHint')}
            </p>
          </div>
          <div className="space-y-1.5">
            <Label>{t('admin.integrations.mcp.form.descriptionLabel')}</Label>
            <Input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t('admin.integrations.mcp.form.descriptionPlaceholder')}
            />
          </div>
          <div className="flex items-center gap-4">
            <Label>{t('admin.integrations.common.categoryLabel')}</Label>
            <div className="flex gap-2">
              <Button
                variant={category === 'system' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setCategory('system')}
                className="cursor-pointer"
              >
                {t('admin.integrations.common.categorySystemOption')}
              </Button>
              <Button
                variant={category === 'platform' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setCategory('platform')}
                className="cursor-pointer"
              >
                {t('admin.integrations.common.categoryPlatformOption')}
              </Button>
            </div>
          </div>
          {category === 'platform' && (
            <div className="space-y-1.5">
              <Label>{t('admin.integrations.common.platformNameLabel')}</Label>
              <Input
                value={platformName}
                onChange={(e) => setPlatformName(e.target.value)}
                placeholder={t('admin.integrations.common.platformNamePlaceholder')}
              />
            </div>
          )}
          {toolsNotice && (
            <p className="text-xs text-warning-600 dark:text-warning-400">{toolsNotice}</p>
          )}
          <div className="grid gap-4 sm:grid-cols-2 items-start">
            <ToolWhitelistField
              label={t('admin.integrations.mcp.whitelist.cacheableLabel')}
              description={t('admin.integrations.mcp.whitelist.cacheableDescription')}
              value={cacheableTools}
              onChange={setCacheableTools}
              tools={serverTools}
              kind="cacheable"
              loading={toolsLoading}
            />
            <ToolWhitelistField
              label={t('admin.integrations.mcp.whitelist.idempotentLabel')}
              description={t('admin.integrations.mcp.whitelist.idempotentDescription')}
              value={idempotentTools}
              onChange={setIdempotentTools}
              tools={serverTools}
              kind="idempotent"
              loading={toolsLoading}
            />
          </div>
          {/* B模式标准: 鉴权由分类派生(platform→用户API Key,system→无鉴权),表单不再配置 */}
          <div className="flex items-center gap-4">
            <Label>{t('admin.integrations.common.enabledLabel')}</Label>
            <Switch checked={enabled} onCheckedChange={setEnabled} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <Label>{t('admin.integrations.mcp.form.timeoutLabel')}</Label>
              <Input
                type="number"
                min={1}
                max={3600}
                placeholder={t('admin.integrations.mcp.form.timeoutPlaceholder')}
                value={invokeTimeout}
                onChange={(e) => setInvokeTimeout(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>{t('admin.integrations.mcp.form.concurrencyLabel')}</Label>
              <Input
                type="number"
                min={1}
                max={64}
                placeholder={t('admin.integrations.mcp.form.concurrencyPlaceholder')}
                value={maxConcurrency}
                onChange={(e) => setMaxConcurrency(e.target.value)}
              />
            </div>
            <p className="text-xs text-muted-foreground col-span-2">
              {t('admin.integrations.mcp.form.stabilityHint')}
            </p>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={submitting}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting ? t('admin.integrations.common.saving') : t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
