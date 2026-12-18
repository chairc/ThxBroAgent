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

import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { Badge } from '@/components/ui/badge'
import { DataPagination } from '@/components/ui/data-pagination'
import { toast } from 'sonner'
import { MoreVertical, Trash2, Plus, Globe, Lock, Search } from 'lucide-react'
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
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { adminApi } from '@/lib/api'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { cn } from '@/lib/utils'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import type { A2AAuthScheme, AdminA2AServer } from '@/lib/api/types'

/**
 * A2A服务可读名称
 *
 * Agent Card的name由服务端回填,缺失时回退服务ID,避免界面上只看到UUID。
 */
function a2aDisplayName(server: AdminA2AServer): string {
  return server.name || server.id
}

/**
 * A2A服务管理视图
 *
 * 与MCP管理类似的布局和交互,支持:
 * - 搜索过滤(按名称/服务ID/平台名/描述/URL)
 * - 启用/禁用切换
 * - 设置类别(系统/平台) — 需超管权限
 * - 删除服务 — 需超管权限
 *
 * 注: 用户级MCP/A2A权限绑定请在「用户管理」页面操作,
 * 此处不再提供按服务维度的授权管理(用户量大时无法一次加载)。
 */
export function A2aManagement({ servers, loading, onRefresh }: { servers: AdminA2AServer[]; loading: boolean; onRefresh: () => Promise<void> }) {
  const { can } = useAuth()
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const canWrite = can('admin.a2a.write')
  const [searchInput, setSearchInput] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [items, setItems] = useState<AdminA2AServer[]>(servers)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [total, setTotal] = useState(servers.length)
  const [localLoading, setLocalLoading] = useState(false)
  const [editDialog, setEditDialog] = useState<{ open: boolean; server: AdminA2AServer | null }>({
    open: false,
    server: null,
  })
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<AdminA2AServer | null>(null)
  const [deleting, setDeleting] = useState(false)
  const loadingVisible = loading || localLoading

  /** 后台分页加载 A2A 服务列表 */
  const loadPage = useCallback(async (targetPage: number, targetSize: number, keyword: string) => {
    setLocalLoading(true)
    try {
      const data = await adminApi.listA2AServers({
        page: targetPage,
        page_size: targetSize,
        search: keyword || undefined,
      })
      setItems(data.a2a_servers || [])
      setTotal(data.pagination?.total ?? (data.a2a_servers?.length ?? 0))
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

  const handleToggleEnabled = async (server: AdminA2AServer) => {
    try {
      await adminApi.setA2AServerEnabled(server.id, !server.enabled)
      toast.success(
        server.enabled
          ? t('admin.integrations.common.toastDisabled', { name: a2aDisplayName(server) })
          : t('admin.integrations.common.toastEnabled', { name: a2aDisplayName(server) }),
      )
      await reloadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.actionFailed'))
    }
  }

  const handleSetCategory = async (server: AdminA2AServer, category: 'system' | 'platform') => {
    if (server.category === category) return
    try {
      await adminApi.updateA2AServer(server.id, { category })
      toast.success(
        t(
          category === 'system'
            ? 'admin.integrations.a2a.toastCategorySystem'
            : 'admin.integrations.a2a.toastCategoryPlatform',
          { name: a2aDisplayName(server) },
        ),
      )
      await reloadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.actionFailed'))
    }
  }

  /** 点击删除按钮,打开确认弹窗 */
  const handleDelete = (server: AdminA2AServer) => {
    setDeleteTarget(server)
  }

  /** 确认删除(弹窗确认按钮) */
  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await adminApi.deleteA2AServer(deleteTarget.id)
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

  // 搜索过滤(服务名/ID/平台/描述/URL 由后台搜索完成)
  const filteredServers = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    if (!query) return items
    return items.filter((s) =>
      (s.name || '').toLowerCase().includes(query) ||
      s.id.toLowerCase().includes(query) ||
      (s.platform_name || '').toLowerCase().includes(query) ||
      (s.description || '').toLowerCase().includes(query) ||
      (s.base_url || '').toLowerCase().includes(query)
    )
  }, [items, searchQuery])

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      {/* 工具栏: 搜索 + 新增 */}
      <div className="flex shrink-0 items-center gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder={t('admin.integrations.a2a.searchPlaceholder')}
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

      {/* 列表区: 仅此区域滚动, 分页固定在内容区底部 */}
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pb-1 pr-1">
      {/* 统计信息 */}
      <p className="text-sm text-muted-foreground">
        {loadingVisible
          ? t('common.loading')
          : searchQuery
            ? t('admin.integrations.a2a.countFiltered', {
                count: total,
                total: servers.length,
              })
            : t('admin.integrations.a2a.count', { count: total })}
      </p>
      {!canWrite && (
        <p className="text-xs text-muted-foreground">
          {t('admin.integrations.a2a.readonlyHint')}
        </p>
      )}

      {/* A2A列表 */}
      {filteredServers.length === 0 && !loadingVisible ? (
        <div className={cn('text-center py-16 text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          <p>
            {searchQuery
              ? t('admin.integrations.a2a.emptySearch')
              : t('admin.integrations.a2a.empty')}
          </p>
        </div>
      ) : (
        <div className={cn('space-y-2', motionEnabled && 'motion-fade-up')}>
          {filteredServers.map((server, index) => (
            <div
              key={server.id}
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
                    <span className="font-medium text-sm" title={server.id}>
                      {a2aDisplayName(server)}
                    </span>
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
                    {server.auth_configured ? (
                      <Badge variant="outline" className="bg-info-50 dark:bg-info-950/40 text-info-600 dark:text-info-400 border-info-200 dark:border-info-800">
                        {t('admin.integrations.a2a.authConfigured')}
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="bg-destructive-50 dark:bg-destructive-950/40 text-destructive-600 dark:text-destructive-400 border-destructive-200 dark:border-destructive-800">
                        {t('admin.integrations.a2a.authNotConfigured')}
                      </Badge>
                    )}
                  </div>
                  {/* 描述 */}
                  {server.description && (
                    <p className="text-xs text-muted-foreground mt-1">{server.description}</p>
                  )}
                  {/* URL */}
                  <p className="text-xs text-muted-foreground mt-1 truncate">
                    {server.base_url}
                  </p>
                </div>

                {/* 操作区 */}
                <div className="flex items-center gap-2 flex-shrink-0">
                  <Switch
                    checked={server.enabled}
                    disabled={!canWrite}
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
                        onClick={() => setEditDialog({ open: true, server })}
                        className="cursor-pointer"
                      >
                        {t('admin.integrations.a2a.menuEdit')}
                      </DropdownMenuItem>
                      {server.category === 'system' ? (
                        <DropdownMenuItem
                          onClick={() => handleSetCategory(server, 'platform')}
                          className="cursor-pointer"
                        >
                          {t('admin.integrations.a2a.menuSetPlatform')}
                        </DropdownMenuItem>
                      ) : (
                        <DropdownMenuItem
                          onClick={() => handleSetCategory(server, 'system')}
                          className="cursor-pointer"
                        >
                          {t('admin.integrations.a2a.menuSetSystem')}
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
        className="shrink-0"
        page={page}
        pageSize={pageSize}
        total={total}
        loading={loadingVisible}
        onPageChange={(nextPage) => void loadPage(nextPage, pageSize, searchQuery)}
        onPageSizeChange={setPageSize}
      />

      {/* 新增/编辑对话框 */}
      <A2aEditDialog
        open={editDialog.open}
        onOpenChange={(open) => setEditDialog({ open, server: editDialog.server })}
        editingServer={editDialog.server}
        onSuccess={() => void reloadAll()}
      />

      {/* 删除确认弹窗 */}
      <Dialog open={deleteTarget !== null} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle className="text-lg font-semibold">{t('common.confirmDelete')}</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
              {t('admin.integrations.a2a.deleteConfirm', {
                name: deleteTarget ? a2aDisplayName(deleteTarget) : '',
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

// ==================== A2A 新增/编辑对话框 ====================

type A2aEditDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  editingServer: AdminA2AServer | null
  onSuccess: () => void
}>

const AUTH_SCHEME_OPTIONS: { value: A2AAuthScheme; label: MessageKey }[] = [
  { value: 'none', label: 'admin.integrations.a2a.authSchemeNone' },
  { value: 'bearer_token', label: 'admin.integrations.a2a.authSchemeBearerToken' },
  { value: 'api_key', label: 'admin.integrations.a2a.authSchemeApiKey' },
  { value: 'static_headers', label: 'admin.integrations.a2a.authSchemeStaticHeaders' },
]

function A2aEditDialog({ open, onOpenChange, editingServer, onSuccess }: A2aEditDialogProps) {
  const { t } = useI18n()
  const [baseUrl, setBaseUrl] = useState('')
  const [category, setCategory] = useState<'system' | 'platform'>('system')
  const [platformName, setPlatformName] = useState('')
  const [enabled, setEnabled] = useState(true)
  const [authScheme, setAuthScheme] = useState<A2AAuthScheme>('none')
  const [authTokenHeader, setAuthTokenHeader] = useState('')
  const [authToken, setAuthToken] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [staticHeaders, setStaticHeaders] = useState('')
  /** 用户是否改动过鉴权配置(未改动时更新请求不携带鉴权字段,避免误清空已存凭证) */
  const [authDirty, setAuthDirty] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  // 打开/编辑对象变化时填充表单: 渲染期比较上一次的入参, 不用 effect 同步
  // 初值为 undefined 哨兵: 首次渲染也执行一次填充, 与改造前 effect 挂载即运行一致
  const [prevEditingServer, setPrevEditingServer] = useState<AdminA2AServer | null | undefined>(undefined)
  const [prevOpen, setPrevOpen] = useState<boolean | undefined>(undefined)
  if (editingServer !== prevEditingServer || open !== prevOpen) {
    setPrevEditingServer(editingServer)
    setPrevOpen(open)
    if (editingServer) {
      setBaseUrl(editingServer.base_url)
      setCategory(editingServer.category)
      setPlatformName(editingServer.platform_name || '')
      setEnabled(editingServer.enabled)
      setAuthScheme(editingServer.auth_scheme || 'none')
      setAuthTokenHeader(editingServer.auth_token_header || '')
    } else {
      setBaseUrl('')
      setCategory('system')
      setPlatformName('')
      setEnabled(true)
      setAuthScheme('none')
      setAuthTokenHeader('')
    }
    // 凭证不回显: 每次打开清空输入,已配置时由badge提示
    setAuthToken('')
    setApiKey('')
    setStaticHeaders('')
    setAuthDirty(false)
  }

  const handleSubmit = async () => {
    if (!baseUrl.trim()) {
      toast.error(t('admin.integrations.a2a.form.urlRequired'))
      return
    }
    if (category === 'platform' && !platformName.trim()) {
      toast.error(t('admin.integrations.a2a.form.platformNameRequired'))
      return
    }

    // 构建鉴权载荷: 策略与凭证分离,凭证按策略落到auth_config
    // 编辑且未改动鉴权时不校验/不提交,避免空输入覆盖已存凭证
    const shouldSendAuth = !editingServer || authDirty
    const authConfig: Record<string, unknown> = {}
    if (shouldSendAuth) {
      if (authScheme === 'bearer_token') {
        if (!authToken.trim()) {
          toast.error(t('admin.integrations.a2a.form.bearerTokenRequired'))
          return
        }
        authConfig.token = authToken.trim()
      } else if (authScheme === 'api_key') {
        if (!apiKey.trim()) {
          toast.error(t('admin.integrations.a2a.form.apiKeyRequired'))
          return
        }
        authConfig.api_key = apiKey.trim()
      } else if (authScheme === 'static_headers') {
        try {
          const parsed = JSON.parse(staticHeaders || '{}')
          if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
            throw new Error(t('admin.integrations.a2a.form.headersNotObject'))
          }
          if (Object.keys(parsed).length === 0) {
            toast.error(t('admin.integrations.a2a.form.headersEmpty'))
            return
          }
          authConfig.headers = parsed
        } catch (err) {
          toast.error(
            err instanceof Error
              ? t('admin.integrations.a2a.form.headersInvalidJson', { message: err.message })
              : t('admin.integrations.a2a.form.headersInvalidJsonBare'),
          )
          return
        }
      }
    }

    const authPayload = {
      auth_scheme: authScheme,
      auth_token_header: authTokenHeader.trim() || undefined,
      auth_config: authConfig,
    }

    setSubmitting(true)
    try {
      if (editingServer) {
        await adminApi.updateA2AServer(editingServer.id, {
          base_url: baseUrl,
          category,
          platform_name: category === 'platform' ? platformName : undefined,
          enabled,
          // 未改动鉴权则省略字段,后端保持原凭证
          ...(shouldSendAuth ? authPayload : {}),
        })
        toast.success(t('admin.integrations.common.updateSuccess'))
      } else {
        await adminApi.createA2AServer({
          base_url: baseUrl,
          category,
          platform_name: category === 'platform' ? platformName : undefined,
          enabled,
          ...authPayload,
        })
        toast.success(t('admin.integrations.common.createSuccess'))
      }
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.integrations.common.actionFailed'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>
            {editingServer
              ? t('admin.integrations.a2a.editTitle')
              : t('admin.integrations.a2a.createTitle')}
          </DialogTitle>
          <DialogDescription>
            {t('admin.integrations.a2a.dialogDescription')}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label>Base URL</Label>
            <Input
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="https://example.com/a2a"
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
          <div className="flex items-center gap-4">
            <Label>{t('admin.integrations.common.enabledLabel')}</Label>
            <Switch checked={enabled} onCheckedChange={setEnabled} />
          </div>

          {/* 出站鉴权: 未配置鉴权的服务会被后端禁止委派 */}
          <div className="space-y-2 rounded-md border p-3">
            <div className="flex items-center justify-between">
              <Label>{t('admin.integrations.a2a.form.outboundAuthLabel')}</Label>
              {editingServer && (
                <span className="text-xs text-muted-foreground">
                  {editingServer.auth_configured
                    ? t('admin.integrations.a2a.form.authConfiguredHint')
                    : t('admin.integrations.a2a.form.authNotConfiguredHint')}
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              {t('admin.integrations.a2a.form.authHint')}
            </p>
            <div className="flex flex-wrap gap-2">
              {AUTH_SCHEME_OPTIONS.map((option) => (
                <Button
                  key={option.value}
                  variant={authScheme === option.value ? 'default' : 'outline'}
                  size="sm"
                  className="cursor-pointer"
                  onClick={() => {
                    if (option.value === authScheme) return
                    setAuthScheme(option.value)
                    setAuthDirty(true)
                  }}
                >
                  {t(option.label)}
                </Button>
              ))}
            </div>
            {authScheme === 'bearer_token' && (
              <Input
                type="password"
                value={authToken}
                onChange={(e) => {
                  setAuthToken(e.target.value)
                  setAuthDirty(true)
                }}
                placeholder={
                  editingServer?.auth_configured
                    ? t('admin.integrations.a2a.form.credentialKeepPlaceholder')
                    : t('admin.integrations.a2a.authSchemeBearerToken')
                }
              />
            )}
            {authScheme === 'api_key' && (
              <div className="space-y-2">
                <Input
                  type="password"
                  value={apiKey}
                  onChange={(e) => {
                    setApiKey(e.target.value)
                    setAuthDirty(true)
                  }}
                  placeholder={
                    editingServer?.auth_configured
                      ? t('admin.integrations.a2a.form.credentialKeepPlaceholder')
                      : t('admin.integrations.a2a.authSchemeApiKey')
                  }
                />
                <Input
                  value={authTokenHeader}
                  onChange={(e) => {
                    setAuthTokenHeader(e.target.value)
                    setAuthDirty(true)
                  }}
                  placeholder={t('admin.integrations.a2a.form.tokenHeaderPlaceholder')}
                />
              </div>
            )}
            {authScheme === 'static_headers' && (
              <Textarea
                value={staticHeaders}
                onChange={(e) => {
                  setStaticHeaders(e.target.value)
                  setAuthDirty(true)
                }}
                placeholder='{"Authorization":"Bearer xxx","X-Api-Key":"xxx"}'
                className="min-h-[72px] font-mono text-xs"
              />
            )}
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
