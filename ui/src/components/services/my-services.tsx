'use client'

import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/defer'
import { Pencil, Plus, RefreshCw, Search, Trash } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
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
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { userServiceApi } from '@/lib/api'
import type {
  CreateUserA2AServerParams,
  CreateUserMCPServerParams,
  UserA2AServer,
  UserMCPServer,
} from '@/lib/api/types'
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
  const { enabled: motionEnabled } = useMotion()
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

  const loadAll = useCallback(async () => {
    setLoading(true)
    try {
      const [mcpData, a2aData] = await Promise.all([
        userServiceApi.listMCPServers(),
        userServiceApi.listA2AServers(),
      ])
      setMcpServers(mcpData.mcp_servers)
      setA2aServers(a2aData.a2a_servers)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '加载我的服务失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(loadAll)
  }, [loadAll])

  // ---------- MCP 操作 ----------
  const openCreateMcp = () => {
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
        toast.success('MCP服务已更新')
        setMcpDialogOpen(false)
        await loadAll()
      } catch (err) {
        toast.error(err instanceof Error ? err.message : '更新失败')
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
      toast.success('MCP服务已创建')
      setMcpDialogOpen(false)
      await loadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '创建失败')
    } finally {
      setMcpSaving(false)
    }
  }

  const toggleMcp = async (server: UserMCPServer) => {
    try {
      await userServiceApi.setMCPServerEnabled(server.server_name, !server.enabled)
      toast.success(`已${server.enabled ? '禁用' : '启用'}「${server.server_name}」`)
      await loadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '操作失败')
    }
  }

  const deleteMcp = async () => {
    if (!mcpDeleteTarget) return
    setDeleting(true)
    try {
      await userServiceApi.deleteMCPServer(mcpDeleteTarget.server_name)
      toast.success('MCP服务已删除')
      setMcpDeleteTarget(null)
      await loadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败')
    } finally {
      setDeleting(false)
    }
  }

  // ---------- A2A 操作 ----------
  const openCreateA2a = () => {
    setEditingA2a(null)
    setA2aBaseUrl('')
    setA2aAuthScheme('bearer_token')
    setA2aTokenHeader('')
    setA2aCredential('')
    setA2aDialogOpen(true)
  }

  const openEditA2a = (server: UserA2AServer) => {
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
    if (editingA2a) {
      setA2aSaving(true)
      try {
        await userServiceApi.updateA2AServer(editingA2a.id, {
          base_url: a2aBaseUrl.trim(),
          auth_scheme: a2aAuthScheme,
          auth_token_header: a2aTokenHeader || undefined,
          auth_config: buildA2aAuthConfig(),
        })
        toast.success('A2A服务已更新')
        setA2aDialogOpen(false)
        await loadAll()
      } catch (err) {
        toast.error(err instanceof Error ? err.message : '更新失败')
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
      toast.success('A2A服务已创建')
      setA2aDialogOpen(false)
      await loadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '创建失败')
    } finally {
      setA2aSaving(false)
    }
  }

  const toggleA2a = async (server: UserA2AServer) => {
    try {
      await userServiceApi.setA2AServerEnabled(server.id, !server.enabled)
      toast.success(`已${server.enabled ? '禁用' : '启用'}「${server.name || server.id}」`)
      await loadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '操作失败')
    }
  }

  const deleteA2a = async () => {
    if (!a2aDeleteTarget) return
    setDeleting(true)
    try {
      await userServiceApi.deleteA2AServer(a2aDeleteTarget.id)
      toast.success('A2A服务已删除')
      setA2aDeleteTarget(null)
      await loadAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败')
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
            <h1 className="text-xl font-semibold">我的服务</h1>
            <p className="text-xs text-muted-foreground">
              自助接入你自己的 MCP / A2A 服务,仅本人可见可用
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative hidden sm:block">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-56 pl-8"
              placeholder="搜索名称/地址"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <Button variant="outline" size="icon" onClick={() => void loadAll()} disabled={loading}>
            <RefreshCw className="h-4 w-4" />
          </Button>
          <Button onClick={tab === 'mcp' ? openCreateMcp : openCreateA2a}>
            <Plus className="mr-1 h-4 w-4" />
            新增{tab === 'mcp' ? 'MCP' : 'A2A'}
          </Button>
        </div>
      </div>

      <div className="flex gap-2 border-b px-4 py-2">
        <Button
          variant={tab === 'mcp' ? 'secondary' : 'ghost'}
          size="sm"
          onClick={() => setTab('mcp')}
        >
          MCP 服务 ({mcpServers.length})
        </Button>
        <Button
          variant={tab === 'a2a' ? 'secondary' : 'ghost'}
          size="sm"
          onClick={() => setTab('a2a')}
        >
          A2A 服务 ({a2aServers.length})
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-auto p-4">
        {loading ? (
          <p className="py-10 text-center text-sm text-muted-foreground">加载中...</p>
        ) : tab === 'mcp' ? (
          visibleMcp.length === 0 ? (
            <EmptyHint text="还没有自建MCP服务,点击右上角新增" motion={motionEnabled} />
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
                          <Badge>启用</Badge>
                        ) : (
                          <Badge variant="secondary">停用</Badge>
                        )}
                      </div>
                      <p className="mt-1 truncate text-xs text-muted-foreground">
                        {server.description || '无描述'}
                      </p>
                      <p className="mt-1 truncate text-xs text-muted-foreground">{server.url}</p>
                    </div>
                    <Switch
                      checked={server.enabled}
                      onCheckedChange={() => void toggleMcp(server)}
                    />
                  </div>
                  <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
                    <span>
                      {server.transport} · 凭证{server.auth_configured ? '已配置' : '未配置'}
                    </span>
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
                  </div>
                </div>
              ))}
            </div>
          )
        ) : visibleA2a.length === 0 ? (
          <EmptyHint text="还没有自建A2A服务,点击右上角新增(必须配置出站鉴权)" motion={motionEnabled} />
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
                        <Badge>启用</Badge>
                      ) : (
                        <Badge variant="secondary">停用</Badge>
                      )}
                    </div>
                    <p className="mt-1 truncate text-xs text-muted-foreground">
                      {server.base_url}
                    </p>
                  </div>
                  <Switch
                    checked={server.enabled}
                    onCheckedChange={() => void toggleA2a(server)}
                  />
                </div>
                <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
                  <span>凭证{server.auth_configured ? '已配置' : '未配置'}</span>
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
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* MCP 新增/编辑 */}
      <Dialog open={mcpDialogOpen} onOpenChange={setMcpDialogOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{editingMcp ? '编辑MCP服务' : '新增MCP服务'}</DialogTitle>
            <DialogDescription>
              仅支持 streamable_http/sse,凭证仅显示脱敏值;平台级凭证请管理员配置。
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="mcp-name">服务名</Label>
              <Input
                id="mcp-name"
                value={mcpName}
                disabled={!!editingMcp}
                placeholder="字母/数字/中划线/下划线,全局唯一"
                onChange={(event) => setMcpName(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="mcp-url">服务URL</Label>
              <Input
                id="mcp-url"
                value={mcpUrl}
                placeholder="https://example.com/mcp"
                onChange={(event) => setMcpUrl(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="mcp-desc">描述</Label>
              <Input
                id="mcp-desc"
                value={mcpDescription}
                onChange={(event) => setMcpDescription(event.target.value)}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>传输方式</Label>
                <select
                  className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                  value={mcpTransport}
                  onChange={(event) =>
                    setMcpTransport(event.target.value as 'streamable_http' | 'sse')
                  }
                >
                  <option value="streamable_http">streamable_http</option>
                  <option value="sse">sse</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <Label>鉴权方式</Label>
                <select
                  className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                  value={mcpAuthScheme}
                  onChange={(event) =>
                    setMcpAuthScheme(event.target.value as 'none' | 'static_headers')
                  }
                >
                  <option value="none">none</option>
                  <option value="static_headers">static_headers</option>
                </select>
              </div>
            </div>
            {mcpAuthScheme === 'static_headers' && (
              <div className="space-y-1.5">
                <Label htmlFor="mcp-headers">请求头(每行 Key: Value)</Label>
                <Textarea
                  id="mcp-headers"
                  rows={4}
                  value={mcpHeaders}
                  placeholder={'Authorization: Bearer ****\nX-Api-Key: ****'}
                  onChange={(event) => setMcpHeaders(event.target.value)}
                />
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setMcpDialogOpen(false)}>
              取消
            </Button>
            <Button
              onClick={() => void saveMcp()}
              disabled={mcpSaving || !mcpUrl.trim() || (!editingMcp && !mcpName.trim())}
            >
              {mcpSaving ? '保存中...' : '保存'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* A2A 新增/编辑 */}
      <Dialog open={a2aDialogOpen} onOpenChange={setA2aDialogOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{editingA2a ? '编辑A2A服务' : '新增A2A服务'}</DialogTitle>
            <DialogDescription>
              出于安全要求,自建A2A必须配置出站鉴权,禁止匿名委派。
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="a2a-url">服务URL</Label>
              <Input
                id="a2a-url"
                value={a2aBaseUrl}
                placeholder="https://example.com"
                onChange={(event) => setA2aBaseUrl(event.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>鉴权方式</Label>
              <select
                className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                value={a2aAuthScheme}
                onChange={(event) =>
                  setA2aAuthScheme(
                    event.target.value as 'static_headers' | 'bearer_token' | 'api_key'
                  )
                }
              >
                <option value="bearer_token">bearer_token</option>
                <option value="api_key">api_key</option>
                <option value="static_headers">static_headers</option>
              </select>
            </div>
            {a2aAuthScheme === 'api_key' && (
              <div className="space-y-1.5">
                <Label htmlFor="a2a-header">令牌头名(默认 X-API-Key)</Label>
                <Input
                  id="a2a-header"
                  value={a2aTokenHeader}
                  onChange={(event) => setA2aTokenHeader(event.target.value)}
                />
              </div>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="a2a-credential">
                {a2aAuthScheme === 'static_headers' ? '请求头(每行 Key: Value)' : '凭证'}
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
                  placeholder="留空或提交脱敏值将保持原凭证"
                  onChange={(event) => setA2aCredential(event.target.value)}
                />
              )}
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setA2aDialogOpen(false)}>
              取消
            </Button>
            <Button
              onClick={() => void saveA2a()}
              disabled={a2aSaving || !a2aBaseUrl.trim()}
            >
              {a2aSaving ? '保存中...' : '保存'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={mcpDeleteTarget !== null}
        onOpenChange={(open) => !open && setMcpDeleteTarget(null)}
        description={`确认删除MCP服务「${mcpDeleteTarget?.server_name ?? ''}」?删除后该服务将不再对你会话可用。`}
        loading={deleting}
        onConfirm={() => void deleteMcp()}
      />
      <ConfirmDialog
        open={a2aDeleteTarget !== null}
        onOpenChange={(open) => !open && setA2aDeleteTarget(null)}
        description={`确认删除A2A服务「${a2aDeleteTarget?.name || a2aDeleteTarget?.id || ''}」?`}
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
