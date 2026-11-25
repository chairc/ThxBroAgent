'use client'

import { useState, useMemo } from 'react'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { Badge } from '@/components/ui/badge'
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
import { useAuth } from '@/providers/auth-provider'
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
  const { user } = useAuth()
  const isSuperAdmin = user?.role === 'super_admin'
  const [searchQuery, setSearchQuery] = useState('')
  const [editDialog, setEditDialog] = useState<{ open: boolean; server: AdminA2AServer | null }>({
    open: false,
    server: null,
  })
  /** 删除确认弹窗目标(非null时显示弹窗) */
  const [deleteTarget, setDeleteTarget] = useState<AdminA2AServer | null>(null)
  const [deleting, setDeleting] = useState(false)

  const handleToggleEnabled = async (server: AdminA2AServer) => {
    try {
      await adminApi.setA2AServerEnabled(server.id, !server.enabled)
      toast.success(`已${server.enabled ? '禁用' : '启用'}「${a2aDisplayName(server)}」`)
      onRefresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '操作失败')
    }
  }

  const handleSetCategory = async (server: AdminA2AServer, category: 'system' | 'platform') => {
    if (server.category === category) return
    try {
      await adminApi.updateA2AServer(server.id, { category })
      toast.success(`已将「${a2aDisplayName(server)}」设置为${category === 'system' ? '系统' : '平台'}A2A`)
      onRefresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '操作失败')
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
      toast.success('删除成功')
      onRefresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '删除失败')
    } finally {
      setDeleting(false)
      setDeleteTarget(null)
    }
  }

  const renderCategoryBadge = (category: string) => {
    if (category === 'platform') {
      return (
        <Badge variant="secondary" className="bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800">
          <Lock className="h-3 w-3 mr-1" />
          平台
        </Badge>
      )
    }
    return (
      <Badge variant="outline" className="bg-green-50 dark:bg-green-950/40 text-green-600 dark:text-green-400 border-green-200 dark:border-green-800">
        <Globe className="h-3 w-3 mr-1" />
        系统
      </Badge>
    )
  }

  // 搜索过滤(按名称/服务ID/平台名/描述/URL)
  const filteredServers = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    if (!query) return servers
    return servers.filter((s) =>
      (s.name || '').toLowerCase().includes(query) ||
      s.id.toLowerCase().includes(query) ||
      (s.platform_name || '').toLowerCase().includes(query) ||
      (s.description || '').toLowerCase().includes(query) ||
      (s.base_url || '').toLowerCase().includes(query)
    )
  }, [servers, searchQuery])

  return (
    <div className="space-y-3">
      {/* 工具栏: 搜索 + 新增 */}
      <div className="flex items-center gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="搜索名称/服务ID/URL..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-8 h-9"
          />
        </div>
        {isSuperAdmin && (
          <Button size="sm" onClick={() => setEditDialog({ open: true, server: null })}>
            <Plus className="h-4 w-4" />
            新增服务
          </Button>
        )}
      </div>

      {/* 统计信息 */}
      <p className="text-sm text-muted-foreground">
        {loading
          ? '加载中...'
          : `共 ${filteredServers.length} 个A2A服务${searchQuery ? ` (从 ${servers.length} 个中过滤)` : ''}`}
      </p>

      {/* A2A列表 */}
      {filteredServers.length === 0 && !loading ? (
        <div className="text-center py-16 text-muted-foreground">
          <p>{searchQuery ? '未找到匹配的A2A服务' : '暂无A2A服务'}</p>
        </div>
      ) : (
        <div className="space-y-2">
          {filteredServers.map((server) => (
            <div
              key={server.id}
              className="p-4 rounded-lg border bg-card hover:shadow-sm transition-shadow"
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
                        平台: {server.platform_name}
                      </span>
                    )}
                    {!server.enabled && (
                      <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground">
                        已停用
                      </span>
                    )}
                    {server.auth_configured ? (
                      <Badge variant="outline" className="bg-blue-50 dark:bg-blue-950/40 text-blue-600 dark:text-blue-400 border-blue-200 dark:border-blue-800">
                        已鉴权
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="bg-red-50 dark:bg-red-950/40 text-red-600 dark:text-red-400 border-red-200 dark:border-red-800">
                        未鉴权·禁止委派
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
                    onCheckedChange={() => handleToggleEnabled(server)}
                  />
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon" className="h-8 w-8 cursor-pointer focus-visible:ring-0">
                        <MoreVertical className="h-4 w-4" />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      {isSuperAdmin && (
                        <>
                          <DropdownMenuItem
                            onClick={() => setEditDialog({ open: true, server })}
                            className="cursor-pointer"
                          >
                            编辑配置
                          </DropdownMenuItem>
                          {server.category === 'system' ? (
                            <DropdownMenuItem
                              onClick={() => handleSetCategory(server, 'platform')}
                              className="cursor-pointer"
                            >
                              设为平台A2A
                            </DropdownMenuItem>
                          ) : (
                            <DropdownMenuItem
                              onClick={() => handleSetCategory(server, 'system')}
                              className="cursor-pointer"
                            >
                              设为系统A2A
                            </DropdownMenuItem>
                          )}
                          <DropdownMenuItem
                            onClick={() => handleDelete(server)}
                            className="cursor-pointer text-destructive"
                          >
                            <Trash2 className="h-4 w-4 mr-2" />
                            删除
                          </DropdownMenuItem>
                        </>
                      )}
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* 新增/编辑对话框 */}
      <A2aEditDialog
        open={editDialog.open}
        onOpenChange={(open) => setEditDialog({ open, server: editDialog.server })}
        editingServer={editDialog.server}
        onSuccess={onRefresh}
      />

      {/* 删除确认弹窗 */}
      <Dialog open={deleteTarget !== null} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle className="text-lg font-semibold">确认删除</DialogTitle>
            <DialogDescription className="text-sm text-muted-foreground leading-relaxed">
              确定删除A2A服务「{deleteTarget ? a2aDisplayName(deleteTarget) : ''}」吗? 此操作不可撤销。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              className="cursor-pointer"
              onClick={() => setDeleteTarget(null)}
              disabled={deleting}
            >
              取消
            </Button>
            <Button
              className="cursor-pointer"
              onClick={confirmDelete}
              disabled={deleting}
            >
              {deleting ? '删除中...' : '确认删除'}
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

const AUTH_SCHEME_OPTIONS: { value: A2AAuthScheme; label: string }[] = [
  { value: 'none', label: '不鉴权(禁止委派)' },
  { value: 'bearer_token', label: 'Bearer Token' },
  { value: 'api_key', label: 'API Key' },
  { value: 'static_headers', label: '自定义请求头' },
]

function A2aEditDialog({ open, onOpenChange, editingServer, onSuccess }: A2aEditDialogProps) {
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
      toast.error('请填写Base URL')
      return
    }
    if (category === 'platform' && !platformName.trim()) {
      toast.error('平台A2A必须填写平台名称')
      return
    }

    // 构建鉴权载荷: 策略与凭证分离,凭证按策略落到auth_config
    // 编辑且未改动鉴权时不校验/不提交,避免空输入覆盖已存凭证
    const shouldSendAuth = !editingServer || authDirty
    const authConfig: Record<string, unknown> = {}
    if (shouldSendAuth) {
      if (authScheme === 'bearer_token') {
        if (!authToken.trim()) {
          toast.error('bearer_token策略需填写Token')
          return
        }
        authConfig.token = authToken.trim()
      } else if (authScheme === 'api_key') {
        if (!apiKey.trim()) {
          toast.error('api_key策略需填写API Key')
          return
        }
        authConfig.api_key = apiKey.trim()
      } else if (authScheme === 'static_headers') {
        try {
          const parsed = JSON.parse(staticHeaders || '{}')
          if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
            throw new Error('headers必须为JSON对象')
          }
          if (Object.keys(parsed).length === 0) {
            toast.error('static_headers策略需填写至少一个请求头')
            return
          }
          authConfig.headers = parsed
        } catch (err) {
          toast.error(err instanceof Error ? `请求头JSON格式错误: ${err.message}` : '请求头JSON格式错误')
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
        toast.success('更新成功')
      } else {
        await adminApi.createA2AServer({
          base_url: baseUrl,
          category,
          platform_name: category === 'platform' ? platformName : undefined,
          enabled,
          ...authPayload,
        })
        toast.success('新增成功')
      }
      onSuccess()
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '操作失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{editingServer ? '编辑A2A服务' : '新增A2A服务'}</DialogTitle>
          <DialogDescription>
            配置A2A服务连接信息和权限分类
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
            <Label>类型</Label>
            <div className="flex gap-2">
              <Button
                variant={category === 'system' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setCategory('system')}
                className="cursor-pointer"
              >
                系统(公共)
              </Button>
              <Button
                variant={category === 'platform' ? 'default' : 'outline'}
                size="sm"
                onClick={() => setCategory('platform')}
                className="cursor-pointer"
              >
                平台(权限控制)
              </Button>
            </div>
          </div>
          {category === 'platform' && (
            <div className="space-y-1.5">
              <Label>平台名称</Label>
              <Input
                value={platformName}
                onChange={(e) => setPlatformName(e.target.value)}
                placeholder="请填写平台名称"
              />
            </div>
          )}
          <div className="flex items-center gap-4">
            <Label>启用</Label>
            <Switch checked={enabled} onCheckedChange={setEnabled} />
          </div>

          {/* 出站鉴权: 未配置鉴权的服务会被后端禁止委派 */}
          <div className="space-y-2 rounded-md border p-3">
            <div className="flex items-center justify-between">
              <Label>出站鉴权</Label>
              {editingServer && (
                <span className="text-xs text-muted-foreground">
                  {editingServer.auth_configured ? '当前已配置(凭证不回显)' : '当前未配置'}
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              未配置鉴权的A2A服务将被安全策略禁止委派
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
                  {option.label}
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
                placeholder={editingServer?.auth_configured ? '已配置,留空则保持不变' : 'Bearer Token'}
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
                  placeholder={editingServer?.auth_configured ? '已配置,留空则保持不变' : 'API Key'}
                />
                <Input
                  value={authTokenHeader}
                  onChange={(e) => {
                    setAuthTokenHeader(e.target.value)
                    setAuthDirty(true)
                  }}
                  placeholder="令牌头名(可选,默认X-API-Key)"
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
            取消
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {submitting ? '保存中...' : '保存'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
