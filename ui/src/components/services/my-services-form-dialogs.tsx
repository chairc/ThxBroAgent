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
 * 我的服务的 MCP / A2A 新增与编辑表单弹窗
 *
 * 承载表单字段状态、请求头文本与鉴权配置的转换、保存请求与结果提示;
 * 服务列表、权限与刷新时机仍由 MyServices 持有
 */
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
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
import { Textarea } from '@/components/ui/textarea'
import { userServiceApi } from '@/lib/api'
import type {
  CreateUserA2AServerParams,
  CreateUserMCPServerParams,
  UserA2AServer,
  UserMCPServer,
} from '@/lib/api/types'
import { useI18n } from '@/i18n/provider'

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

/** 按鉴权方式提取 A2A 编辑表单的初始凭证文本(新建时为空) */
function initialA2aCredential(server: UserA2AServer | null): string {
  if (!server) return ''
  if (server.auth_scheme === 'static_headers') {
    const headers = Object.fromEntries(
      Object.entries(server.auth_config_masked)
        .filter(([key]) => key.startsWith('headers.'))
        .map(([key, value]) => [key.slice('headers.'.length), value])
    )
    return formatHeaders(headers)
  }
  if (server.auth_scheme === 'bearer_token') {
    return server.auth_config_masked.token ?? ''
  }
  return server.auth_config_masked.api_key ?? ''
}

/** MCP 表单弹窗的 props */
type McpServiceDialogProps = Readonly<{
  editing: UserMCPServer | null
  canWrite: boolean
  onClose: () => void
  onSaved: () => Promise<void>
}>

/**
 * MCP 服务新增/编辑表单弹窗
 *
 * Args:
 *   editing: 待编辑服务, 为 null 表示新增
 *   canWrite: 是否具备写权限
 *   onClose: 关闭弹窗回调
 *   onSaved: 保存成功并关闭后的刷新回调
 */
export function McpServiceDialog({ editing, canWrite, onClose, onSaved }: McpServiceDialogProps) {
  const { t } = useI18n()
  const [name, setName] = useState(editing?.server_name ?? '')
  const [url, setUrl] = useState(editing?.url ?? '')
  const [description, setDescription] = useState(editing?.description ?? '')
  const [transport, setTransport] = useState<'streamable_http' | 'sse'>(
    editing ? (editing.transport as 'streamable_http' | 'sse') : 'streamable_http',
  )
  const [authScheme, setAuthScheme] = useState<'none' | 'static_headers'>(
    editing ? editing.auth_scheme : 'none',
  )
  const [headersText, setHeadersText] = useState(
    editing ? formatHeaders(editing.headers_masked) : '',
  )
  const [saving, setSaving] = useState(false)

  const saveMcp = async () => {
    if (!canWrite) return
    const headers = parseHeaders(headersText)
    if (editing) {
      const params: Partial<CreateUserMCPServerParams> = {
        url: url.trim(),
        description,
        transport,
        auth_scheme: authScheme,
        headers: authScheme === 'static_headers' ? headers : undefined,
      }
      setSaving(true)
      try {
        await userServiceApi.updateMCPServer(editing.server_name, params)
        toast.success(t('services.mcp.updated'))
        onClose()
        await onSaved()
      } catch (err) {
        toast.error(err instanceof Error ? err.message : t('services.list.updateFailed'))
      } finally {
        setSaving(false)
      }
      return
    }

    const params: CreateUserMCPServerParams = {
      server_name: name.trim(),
      url: url.trim(),
      description,
      transport,
      auth_scheme: authScheme,
      headers: authScheme === 'static_headers' ? headers : undefined,
    }
    setSaving(true)
    try {
      await userServiceApi.createMCPServer(params)
      toast.success(t('services.mcp.created'))
      onClose()
      await onSaved()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.createFailed'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose()
      }}
    >
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {editing ? t('services.mcp.editTitle') : t('services.mcp.createTitle')}
          </DialogTitle>
          <DialogDescription>{t('services.mcp.description')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="mcp-name">{t('services.mcp.nameLabel')}</Label>
            <Input
              id="mcp-name"
              value={name}
              disabled={!!editing}
              placeholder={t('services.mcp.namePlaceholder')}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="mcp-url">{t('services.form.urlLabel')}</Label>
            <Input
              id="mcp-url"
              value={url}
              placeholder={t('services.mcp.urlPlaceholder')}
              onChange={(event) => setUrl(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="mcp-desc">{t('services.mcp.descriptionLabel')}</Label>
            <Input
              id="mcp-desc"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label>{t('services.mcp.transportLabel')}</Label>
              <Select
                value={transport}
                onValueChange={(value) =>
                  setTransport(value as 'streamable_http' | 'sse')
                }
              >
                <SelectTrigger className="h-9">
                  <SelectValue placeholder={transport} />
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
                value={authScheme}
                onValueChange={(value) =>
                  setAuthScheme(value as 'none' | 'static_headers')
                }
              >
                <SelectTrigger className="h-9">
                  <SelectValue placeholder={authScheme} />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">none</SelectItem>
                  <SelectItem value="static_headers">static_headers</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          {authScheme === 'static_headers' && (
            <div className="space-y-1.5">
              <Label htmlFor="mcp-headers">{t('services.form.headersLabel')}</Label>
              <Textarea
                id="mcp-headers"
                rows={4}
                value={headersText}
                placeholder={t('services.mcp.headersPlaceholder')}
                onChange={(event) => setHeadersText(event.target.value)}
              />
            </div>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onClose()}>
            {t('common.cancel')}
          </Button>
          <Button
            onClick={() => void saveMcp()}
            disabled={saving || !url.trim() || (!editing && !name.trim())}
          >
            {saving ? t('services.form.saving') : t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** A2A 表单弹窗的 props */
type A2aServiceDialogProps = Readonly<{
  editing: UserA2AServer | null
  canWrite: boolean
  onClose: () => void
  onSaved: () => Promise<void>
}>

/**
 * A2A 服务新增/编辑表单弹窗
 *
 * Args:
 *   editing: 待编辑服务, 为 null 表示新增
 *   canWrite: 是否具备写权限
 *   onClose: 关闭弹窗回调
 *   onSaved: 保存成功并关闭后的刷新回调
 */
export function A2aServiceDialog({ editing, canWrite, onClose, onSaved }: A2aServiceDialogProps) {
  const { t } = useI18n()
  const [baseUrl, setBaseUrl] = useState(editing?.base_url ?? '')
  const [authScheme, setAuthScheme] = useState<'static_headers' | 'bearer_token' | 'api_key'>(
    editing ? editing.auth_scheme : 'bearer_token',
  )
  const [tokenHeader, setTokenHeader] = useState(editing?.auth_token_header ?? '')
  const [credential, setCredential] = useState(() => initialA2aCredential(editing))
  const [saving, setSaving] = useState(false)

  const buildAuthConfig = (): Record<string, unknown> => {
    if (authScheme === 'static_headers') {
      return { headers: parseHeaders(credential) }
    }
    if (authScheme === 'bearer_token') {
      return { token: credential }
    }
    return { api_key: credential }
  }

  const saveA2a = async () => {
    if (!canWrite) return
    if (editing) {
      setSaving(true)
      try {
        await userServiceApi.updateA2AServer(editing.id, {
          base_url: baseUrl.trim(),
          auth_scheme: authScheme,
          auth_token_header: tokenHeader || undefined,
          auth_config: buildAuthConfig(),
        })
        toast.success(t('services.a2a.updated'))
        onClose()
        await onSaved()
      } catch (err) {
        toast.error(err instanceof Error ? err.message : t('services.list.updateFailed'))
      } finally {
        setSaving(false)
      }
      return
    }

    const params: CreateUserA2AServerParams = {
      base_url: baseUrl.trim(),
      auth_scheme: authScheme,
      auth_token_header: tokenHeader || undefined,
      auth_config: buildAuthConfig(),
    }
    setSaving(true)
    try {
      await userServiceApi.createA2AServer(params)
      toast.success(t('services.a2a.created'))
      onClose()
      await onSaved()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('services.list.createFailed'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose()
      }}
    >
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {editing ? t('services.a2a.editTitle') : t('services.a2a.createTitle')}
          </DialogTitle>
          <DialogDescription>{t('services.a2a.description')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="a2a-url">{t('services.form.urlLabel')}</Label>
            <Input
              id="a2a-url"
              value={baseUrl}
              placeholder={t('services.a2a.urlPlaceholder')}
              onChange={(event) => setBaseUrl(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label>{t('services.form.authLabel')}</Label>
            <Select
              value={authScheme}
              onValueChange={(value) =>
                setAuthScheme(
                  value as 'static_headers' | 'bearer_token' | 'api_key'
                )
              }
            >
              <SelectTrigger className="h-9">
                <SelectValue placeholder={authScheme} />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="bearer_token">bearer_token</SelectItem>
                <SelectItem value="api_key">api_key</SelectItem>
                <SelectItem value="static_headers">static_headers</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {authScheme === 'api_key' && (
            <div className="space-y-1.5">
              <Label htmlFor="a2a-header">{t('services.a2a.tokenHeaderLabel')}</Label>
              <Input
                id="a2a-header"
                value={tokenHeader}
                onChange={(event) => setTokenHeader(event.target.value)}
              />
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="a2a-credential">
              {authScheme === 'static_headers'
                ? t('services.form.headersLabel')
                : t('services.form.credentialLabel')}
            </Label>
            {authScheme === 'static_headers' ? (
              <Textarea
                id="a2a-credential"
                rows={4}
                value={credential}
                onChange={(event) => setCredential(event.target.value)}
              />
            ) : (
              <Input
                id="a2a-credential"
                type="password"
                value={credential}
                placeholder={t('services.a2a.credentialPlaceholder')}
                onChange={(event) => setCredential(event.target.value)}
              />
            )}
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onClose()}>
            {t('common.cancel')}
          </Button>
          <Button
            onClick={() => void saveA2a()}
            disabled={saving || !baseUrl.trim()}
          >
            {saving ? t('services.form.saving') : t('common.save')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
