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

import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import { Pencil, Plus, Search, Trash } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { userServiceApi } from '@/lib/api'
import { useRefresh } from '@/hooks/use-refresh'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { AssetNoPermission, AssetReadonlyHint } from '@/components/asset-permission-gate'
import type {
  CreateUserA2AServerParams,
  CreateUserMCPServerParams,
  UserA2AServer,
  UserMCPServer,
} from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'

type ServiceTab = 'mcp' | 'a2a'

/** 将 "Key: Value" 多行文本解析为请求头字典(空行忽略) */
function parseHeaders(text: string): Record<string, string> {
  const headers: Record<string, string> = {}
  for (const line of text.split('\n')) {
    const idx = line.indexOf(':')
    if (idx <= 0) continue
    const key = line.slice(0, idx).trim()
    const value = line.slice(idx + 1).trim()
    if (key && value) headers[key] = value
  }
  return headers
}

/** 将请求头字典格式化为可编辑文本(脱敏值原样保留,提交时会沿用原凭证) */
function formatHeaders(headers: Record<string, string> | undefined): string {
  return Object.entries(headers ?? {})
    .map(([key, value]) => `${key}: ${value}`)
    .join('\n')
}

/**
 * 我的服务(普通用户自助配置MCP/A2A)
 *
 * 只展示当前登录用户自建的服务,系统/平台全局配置不在此处出现;
 * 凭证仅显示脱敏值,编辑保存时回传脱敏值可保持原凭证不变。
 */
export function MyServices() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { canRead: canReadMcp, canWrite: canWriteMcp } = useAssetPermission(
    'asset.mcp.read',
    'asset.mcp.write',
  )
  const { canRead: canReadA2a, canWrite: canWriteA2a } = useAssetPermission(
    'asset.a2a.read',
    'asset.a2a.write',
  )
  const [tab, setTab] = useState<ServiceTab>('mcp')
  const [mcpServers, setMcpServers] = useState<UserMCPServer[]>([])
  const [a2aServers, setA2aServers] = useState<UserA2AServer[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')

  // ---------- MCP 表单 ----------
  const [mcpDialogOpen, setMcpDialogOpen] = useState(false)
  const [editingMcp, setEditingMcp] = useState<UserMCPServer | null>(null)
  const [mcpName, setMcpName] = useState('')
  const [mcpUrl, setMcpUrl] = useState('')
  const [mcpDescription, setMcpDescription] = useState('')
  const [mcpTransport, setMcpTransport] = useState<'streamable_http' | 'sse'>('streamable_http')
  const [mcpAuthScheme, setMcpAuthScheme] = useState<'none' | 'static_headers'>('none')
  const [mcpHeaders, setMcpHeaders] = useState('')
  const [mcpSaving, setMcpSaving] = useState(false)

  // ---------- A2A 表单 ----------
  const [a2aDialogOpen, setA2aDialogOpen] = useState(false)
  const [editingA2a, setEditingA2a] = useState<UserA2AServer | null>(null)
  const [a2aBaseUrl, setA2aBaseUrl] = useState('')
  const [a2aAuthScheme, setA2aAuthScheme] =
    useState<'static_headers' | 'bearer_token' | 'api_key'>('bearer_token')
  const [a2aTokenHeader, setA2aTokenHeader] = useState('')
  const [a2aCredential, setA2aCredential] = useState('')
  const [a2aSaving, setA2aSaving] = useState(false)

  const [mcpDeleteTarget, setMcpDeleteTarget] = useState<UserMCPServer | null>(null)
  const [a2aDeleteTarget, setA2aDeleteTarget] = useState<UserA2AServer | null>(null)
  const [deleting, setDeleting] = useState(false)

  const loadAllowed = useCallback(async () => {
    if (!canReadMcp && !canReadA2a) return
    setLoading(true)
    try {
      const [mcpData, a2aData] = await Promise.all([
        canReadMcp ? userServiceApi.listMCPServers() : Promise.resolve(null),
        canReadA2a ? userServiceApi.listA2AServers() : Promise.resolve(null),
      ])
      if (mcpData) setMcpServers(mcpData.mcp_servers)
      if (a2aData) setA2aServers(a2aData.a2a_servers)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [canReadMcp, canReadA2a, t])

  useEffect(() => {
    if (!canReadMcp && !canReadA2a) return undefined
    deferTask(loadAllowed)
  }, [canReadMcp, canReadA2a, loadAllowed])

  const { refreshing, refresh } = useRefresh(loadAllowed)

  if (!canReadMcp && !canReadA2a) {
    return <AssetNoPermission />
  }

  const activeTab: ServiceTab = tab === 'mcp'
    ? (canReadMcp ? 'mcp' : 'a2a')
    : (canReadA2a ? 'a2a' : 'mcp')
  const canWriteActive = activeTab === 'mcp' ? canWriteMcp : canWriteA2a

  // ---------- MCP 操作 ----------
  const openCreateMcp = () => {
    if (!canWriteMcp) return
    setEditingMcp(null)
    setMcpName('')
    setMcpUrl('')
    setMcpDescription('')
    setMcpTransport('streamable_http')
    setMcpAuthScheme('none')
    setMcpHeaders('')
    setMcpDialogOpen(true)
  }

  const openEditMcp = (server: UserMCPServer) => {
    if (!canWriteMcp) return
    setEditingMcp(server)
    setMcpName(server.server_name)
    setMcpUrl(server.url ?? '')
    setMcpDescription(server.description ?? '')
    setMcpTransport(server.transport as 'streamable_http' | 'sse')
    setMcpAuthScheme(server.auth_scheme)
    setMcpHeaders(formatHeaders(server.headers_masked))
    setMcpDialogOpen(true)
  }

  const saveMcp = async () => {
    if (!canWriteMcp) return
    const headers = parseHeaders(mcpHeaders)
    if (editingMcp) {
      const params: Partial<CreateUserMCPServerParams> = {
        url: mcpUrl.trim(),
        description: mcpDescription,
        transport: mcpTransport,
        auth_scheme: mcpAuthScheme,
        headers: mcpAuthScheme === 'static_headers' ? headers : undefined,
      }
      setMcpSaving(true)
      try {
        await userServiceApi.updateMCPServer(editingMcp.server_name, params)
        toast.success(t('services.mcp.updated'))
        setMcpDialogOpen(false)
        await loadAllowed()
      } catch (err) {
        toast.error(err instanceof Error ? err.message : t('services.list.updateFailed'))
      } finally {
        setMcpSaving(false)
      }
      return
    }

    const params: CreateUserMCPServerParams = {
      server_name: mcpName.trim(),
      url: mcpUrl.trim(),
      description: mcpDescription,
      transport: mcpTransport,
      auth_scheme: mcpAuthScheme,
      headers: mcpAuthScheme === 'static_headers' ? headers : undefined,
    }
    setMcpSaving(true)
    try {
      await userServiceApi.createMCPServer(params)
      toast.success(t('services.mcp.created'))
      setMcpDialogOpen(false)
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.createFailed'))
    } finally {
      setMcpSaving(false)
    }
  }

  const toggleMcp = async (server: UserMCPServer) => {
    if (!canWriteMcp) return
    try {
      await userServiceApi.setMCPServerEnabled(server.server_name, !server.enabled)
      toast.success(
        t(server.enabled ? 'services.list.toastDisabled' : 'services.list.toastEnabled', {
          name: server.server_name,
        }),
      )
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.actionFailed'))
    }
  }

  const deleteMcp = async () => {
    if (!canWriteMcp || !mcpDeleteTarget) return
    setDeleting(true)
    try {
      await userServiceApi.deleteMCPServer(mcpDeleteTarget.server_name)
      toast.success(t('services.mcp.deleted'))
      setMcpDeleteTarget(null)
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.deleteFailed'))
    } finally {
      setDeleting(false)
    }
  }

  // ---------- A2A 操作 ----------
  const openCreateA2a = () => {
    if (!canWriteA2a) return
    setEditingA2a(null)
    setA2aBaseUrl('')
    setA2aAuthScheme('bearer_token')
    setA2aTokenHeader('')
    setA2aCredential('')
    setA2aDialogOpen(true)
  }

  const openEditA2a = (server: UserA2AServer) => {
    if (!canWriteA2a) return
    setEditingA2a(server)
    setA2aBaseUrl(server.base_url)
    setA2aAuthScheme(server.auth_scheme)
    setA2aTokenHeader(server.auth_token_header ?? '')
    if (server.auth_scheme === 'static_headers') {
      const headers = Object.fromEntries(
        Object.entries(server.auth_config_masked)
          .filter(([key]) => key.startsWith('headers.'))
          .map(([key, value]) => [key.slice('headers.'.length), value])
      )
      setA2aCredential(formatHeaders(headers))
    } else if (server.auth_scheme === 'bearer_token') {
      setA2aCredential(server.auth_config_masked.token ?? '')
    } else {
      setA2aCredential(server.auth_config_masked.api_key ?? '')
    }
    setA2aDialogOpen(true)
  }

  const buildA2aAuthConfig = (): Record<string, unknown> => {
    if (a2aAuthScheme === 'static_headers') {
      return { headers: parseHeaders(a2aCredential) }
    }
    if (a2aAuthScheme === 'bearer_token') {
      return { token: a2aCredential }
    }
    return { api_key: a2aCredential }
  }

  const saveA2a = async () => {
    if (!canWriteA2a) return
    if (editingA2a) {
      setA2aSaving(true)
      try {
        await userServiceApi.updateA2AServer(editingA2a.id, {
          base_url: a2aBaseUrl.trim(),
          auth_scheme: a2aAuthScheme,
          auth_token_header: a2aTokenHeader || undefined,
          auth_config: buildA2aAuthConfig(),
        })
        toast.success(t('services.a2a.updated'))
        setA2aDialogOpen(false)
        await loadAllowed()
      } catch (err) {
        toast.error(err instanceof Error ? err.message : t('services.list.updateFailed'))
      } finally {
        setA2aSaving(false)
      }
      return
    }

    const params: CreateUserA2AServerParams = {
      base_url: a2aBaseUrl.trim(),
      auth_scheme: a2aAuthScheme,
      auth_token_header: a2aTokenHeader || undefined,
      auth_config: buildA2aAuthConfig(),
    }
    setA2aSaving(true)
    try {
      await userServiceApi.createA2AServer(params)
      toast.success(t('services.a2a.created'))
      setA2aDialogOpen(false)
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.createFailed'))
    } finally {
      setA2aSaving(false)
    }
  }

  const toggleA2a = async (server: UserA2AServer) => {
    if (!canWriteA2a) return
    try {
      await userServiceApi.setA2AServerEnabled(server.id, !server.enabled)
      toast.success(
        t(server.enabled ? 'services.list.toastDisabled' : 'services.list.toastEnabled', {
          name: server.name || server.id,
        }),
      )
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.actionFailed'))
    }
  }

  const deleteA2a = async () => {
    if (!canWriteA2a || !a2aDeleteTarget) return
    setDeleting(true)
    try {
      await userServiceApi.deleteA2AServer(a2aDeleteTarget.id)
      toast.success(t('services.a2a.deleted'))
      setA2aDeleteTarget(null)
      await loadAllowed()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.deleteFailed'))
    } finally {
      setDeleting(false)
    }
  }

  const keyword = search.trim().toLowerCase()
  const visibleMcp = mcpServers.filter((server) =>
    !keyword || [server.server_name, server.description, server.url]
      .some((value) => (value ?? '').toLowerCase().includes(keyword))
  )
  const visibleA2a = a2aServers.filter((server) =>
    !keyword || [server.name, server.id, server.base_url]
      .some((value) => (value ?? '').toLowerCase().includes(keyword))
  )

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-3 border-b px-4 py-4">
        <div className="flex min-w-0 items-center gap-2">
          <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS} />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold">{t('services.list.title')}</h1>
            <p className="text-xs text-muted-foreground">{t('services.list.subtitle')}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative hidden sm:block">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-56 pl-8"
              placeholder={t('services.list.searchPlaceholder')}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <Button variant="outline" size="icon" onClick={() => void refresh()} disabled={loading || refreshing}>
            <RefreshIcon spinning={refreshing} className="h-4 w-4" />
          </Button>
          {canWriteActive && (
            <Button onClick={activeTab === 'mcp' ? openCreateMcp : openCreateA2a}>
              <Plus className="mr-1 h-4 w-4" />
              {t('services.list.create', { name: activeTab === 'mcp' ? 'MCP' : 'A2A' })}
            </Button>
          )}
        </div>
      </div>

      <div className="flex gap-2 border-b px-4 py-2">
        {canReadMcp && (
          <Button
            variant={activeTab === 'mcp' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setTab('mcp')}
          >
            {t('services.list.tabMcp', { count: mcpServers.length })}
          </Button>
        )}
        {canReadA2a && (
          <Button
            variant={activeTab === 'a2a' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setTab('a2a')}
          >
            {t('services.list.tabA2a', { count: a2aServers.length })}
          </Button>
        )}
      </div>

      {!canWriteActive && <AssetReadonlyHint className="mx-4 mt-3" />}

      <RefreshableContent
        refreshing={refreshing && (mcpServers.length > 0 || a2aServers.length > 0)}
        className="min-h-0 flex-1"
        contentClassName="h-full overflow-auto p-4"
      >
        {loading && mcpServers.length === 0 && a2aServers.length === 0 ? (
          <p className="py-10 text-center text-sm text-muted-foreground">{t('common.loading')}</p>
        ) : activeTab === 'mcp' ? (
          visibleMcp.length === 0 ? (
            <EmptyHint text={t('services.list.emptyMcp')} motion={motionEnabled} />
          ) : (
            <div className="grid gap-3 lg:grid-cols-2">
              {visibleMcp.map((server, index) => (
                <div
                  key={server.server_name}
                  className={`rounded-lg border bg-card p-4${motionEnabled ? ' motion-list-item' : ''}`}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate font-medium">{server.server_name}</span>
                        <Badge variant="outline">{server.auth_scheme}</Badge>
                        {server.enabled ? (
                          <Badge>{t('services.list.enabled')}</Badge>
                        ) : (
                          <Badge variant="secondary">{t('services.list.disabled')}</Badge>
                        )}
                      </div>
                      <p className="mt-1 truncate text-xs text-muted-foreground">
                        {server.description || t('services.list.noDescription')}
                      </p>
                      <p className="mt-1 truncate text-xs text-muted-foreground">{server.url}</p>
                    </div>
                    {canWriteMcp && (
                      <Switch
                        checked={server.enabled}
                        onCheckedChange={() => void toggleMcp(server)}
                      />
                    )}
                  </div>
                  <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
                    <span>
                      {t('services.list.mcpMeta', {
                        transport: server.transport,
                        status: server.auth_configured
                          ? t('services.list.authConfigured')
                          : t('services.list.authNotConfigured'),
                      })}
                    </span>
                    {canWriteMcp && (
                      <div className="flex items-center gap-1">
                        <Button variant="ghost" size="icon" onClick={() => openEditMcp(server)}>
                          <Pencil className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => setMcpDeleteTarget(server)}
                        >
                          <Trash className="h-4 w-4 text-destructive" />
                        </Button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )
        ) : visibleA2a.length === 0 ? (
          <EmptyHint text={t('services.list.emptyA2a')} motion={motionEnabled} />
        ) : (
          <div className="grid gap-3 lg:grid-cols-2">
            {visibleA2a.map((server, index) => (
              <div
                key={server.id}
                className={`rounded-lg border bg-card p-4${motionEnabled ? ' motion-list-item' : ''}`}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate font-medium">{server.name || server.id}</span>
                      <Badge variant="outline">{server.auth_scheme}</Badge>
                      {server.enabled ? (
                        <Badge>{t('services.list.enabled')}</Badge>
                      ) : (
                        <Badge variant="secondary">{t('services.list.disabled')}</Badge>
                      )}
                    </div>
                    <p className="mt-1 truncate text-xs text-muted-foreground">
                      {server.base_url}
                    </p>
                  </div>
                  {canWriteA2a && (
                    <Switch
                      checked={server.enabled}
                      onCheckedChange={() => void toggleA2a(server)}
                    />
                  )}
                </div>
                <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
                  <span>
                    {t('services.list.credentials', {
                      status: server.auth_configured
                        ? t('services.list.authConfigured')
                        : t('services.list.authNotConfigured'),
                    })}
                  </span>
                  {canWriteA2a && (
                    <div className="flex items-center gap-1">
                      <Button variant="ghost" size="icon" onClick={() => openEditA2a(server)}>
                        <Pencil className="h-4 w-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => setA2aDeleteTarget(server)}
                      >
                        <Trash className="h-4 w-4 text-destructive" />
                      </Button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </RefreshableContent>

      {/* MCP 新增/编辑 */}
      <Dialog open={mcpDialogOpen} onOpenChange={setMcpDialogOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>
              {editingMcp ? t('services.mcp.editTitle') : t('services.mcp.createTitle')}
            </DialogTitle>
            <DialogDescription>{t('services.mcp.description')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="mcp-name">{t('services.mcp.nameLabel')}</Label>
              <Input
                id="mcp-name"
                value={mcpName}
                disabled={!!editingMcp}
                placeholder={t('services.mcp.namePlaceholder')}
                onChange={(event) => setMcpName(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="mcp-url">{t('services.form.urlLabel')}</Label>
              <Input
                id="mcp-url"
                value={mcpUrl}
                placeholder={t('services.mcp.urlPlaceholder')}
                onChange={(event) => setMcpUrl(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="mcp-desc">{t('services.mcp.descriptionLabel')}</Label>
              <Input
                id="mcp-desc"
                value={mcpDescription}
                onChange={(event) => setMcpDescription(event.target.value)}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>{t('services.mcp.transportLabel')}</Label>
                <Select
                  value={mcpTransport}
                  onValueChange={(value) =>
                    setMcpTransport(value as 'streamable_http' | 'sse')
                  }
                >
                  <SelectTrigger className="h-9">
                    <SelectValue placeholder={mcpTransport} />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="streamable_http">streamable_http</SelectItem>
                    <SelectItem value="sse">sse</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>{t('services.form.authLabel')}</Label>
                <Select
                  value={mcpAuthScheme}
                  onValueChange={(value) =>
                    setMcpAuthScheme(value as 'none' | 'static_headers')
                  }
                >
                  <SelectTrigger className="h-9">
                    <SelectValue placeholder={mcpAuthScheme} />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">none</SelectItem>
                    <SelectItem value="static_headers">static_headers</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            {mcpAuthScheme === 'static_headers' && (
              <div className="space-y-1.5">
                <Label htmlFor="mcp-headers">{t('services.form.headersLabel')}</Label>
                <Textarea
                  id="mcp-headers"
                  rows={4}
                  value={mcpHeaders}
                  placeholder={t('services.mcp.headersPlaceholder')}
                  onChange={(event) => setMcpHeaders(event.target.value)}
                />
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setMcpDialogOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              onClick={() => void saveMcp()}
              disabled={mcpSaving || !mcpUrl.trim() || (!editingMcp && !mcpName.trim())}
            >
              {mcpSaving ? t('services.form.saving') : t('common.save')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* A2A 新增/编辑 */}
      <Dialog open={a2aDialogOpen} onOpenChange={setA2aDialogOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>
              {editingA2a ? t('services.a2a.editTitle') : t('services.a2a.createTitle')}
            </DialogTitle>
            <DialogDescription>{t('services.a2a.description')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="a2a-url">{t('services.form.urlLabel')}</Label>
              <Input
                id="a2a-url"
                value={a2aBaseUrl}
                placeholder={t('services.a2a.urlPlaceholder')}
                onChange={(event) => setA2aBaseUrl(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>{t('services.form.authLabel')}</Label>
              <Select
                value={a2aAuthScheme}
                onValueChange={(value) =>
                  setA2aAuthScheme(
                    value as 'static_headers' | 'bearer_token' | 'api_key'
                  )
                }
              >
                <SelectTrigger className="h-9">
                  <SelectValue placeholder={a2aAuthScheme} />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="bearer_token">bearer_token</SelectItem>
                  <SelectItem value="api_key">api_key</SelectItem>
                  <SelectItem value="static_headers">static_headers</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {a2aAuthScheme === 'api_key' && (
              <div className="space-y-1.5">
                <Label htmlFor="a2a-header">{t('services.a2a.tokenHeaderLabel')}</Label>
                <Input
                  id="a2a-header"
                  value={a2aTokenHeader}
                  onChange={(event) => setA2aTokenHeader(event.target.value)}
                />
              </div>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="a2a-credential">
                {a2aAuthScheme === 'static_headers'
                  ? t('services.form.headersLabel')
                  : t('services.form.credentialLabel')}
              </Label>
              {a2aAuthScheme === 'static_headers' ? (
                <Textarea
                  id="a2a-credential"
                  rows={4}
                  value={a2aCredential}
                  onChange={(event) => setA2aCredential(event.target.value)}
                />
              ) : (
                <Input
                  id="a2a-credential"
                  type="password"
                  value={a2aCredential}
                  placeholder={t('services.a2a.credentialPlaceholder')}
                  onChange={(event) => setA2aCredential(event.target.value)}
                />
              )}
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setA2aDialogOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              onClick={() => void saveA2a()}
              disabled={a2aSaving || !a2aBaseUrl.trim()}
            >
              {a2aSaving ? t('services.form.saving') : t('common.save')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={mcpDeleteTarget !== null}
        onOpenChange={(open) => !open && setMcpDeleteTarget(null)}
        title={t('common.confirmDelete')}
        description={t('services.mcp.deleteConfirm', {
          name: mcpDeleteTarget?.server_name ?? '',
        })}
        confirmText={t('common.confirmDelete')}
        cancelText={t('common.cancel')}
        loading={deleting}
        onConfirm={() => void deleteMcp()}
      />
      <ConfirmDialog
        open={a2aDeleteTarget !== null}
        onOpenChange={(open) => !open && setA2aDeleteTarget(null)}
        title={t('common.confirmDelete')}
        description={t('services.a2a.deleteConfirm', {
          name: a2aDeleteTarget?.name || a2aDeleteTarget?.id || '',
        })}
        confirmText={t('common.confirmDelete')}
        cancelText={t('common.cancel')}
        loading={deleting}
        onConfirm={() => void deleteA2a()}
      />
    </div>
  )
}

function EmptyHint({ text, motion }: { text: string; motion?: boolean }) {
  return (
    <div className={`flex flex-col items-center justify-center gap-2 py-16 text-sm text-muted-foreground${motion ? ' motion-fade-up' : ''}`}>
      <p>{text}</p>
    </div>
  )
}
