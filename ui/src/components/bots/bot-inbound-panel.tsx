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

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Copy, KeyRound, Loader2, ShieldOff } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  botApi,
  buildBotInboundBaseUrl,
  type AdminBot,
  type BotInboundClient,
  type BotInboundClientIssued,
} from '@/lib/api/bots'
import { buildInboundAuthHeaderLines } from '@/lib/bots/bot-inbound'
import { deferTask } from '@/lib/ui/defer'
import { useHydrated } from '@/hooks/use-hydrated'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'

const SCHEMES = [
  { value: 'bearer', label: 'Bearer' },
  { value: 'api_key', label: 'API Key' },
  { value: 'hmac', label: 'HMAC' },
] as const

const SCHEME_LABEL: Record<string, string> = {
  bearer: 'Bearer',
  api_key: 'API Key',
  hmac: 'HMAC',
}

function formatTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

/**
 * U6 入站协议页签
 *
 * 只使用既有的 Bot 目录与入站凭证接口（GET/POST/DELETE /bots/{id}/inbound-clients），
 * 展示 Bot 对外地址、凭证状态与调用示例；凭证明文只在下发响应中出现一次。
 */
export function BotInboundPanel({
  bots,
  canWrite = true,
}: {
  bots: AdminBot[]
  canWrite?: boolean
}) {
  const { t } = useI18n()
  const manageable = useMemo(() => bots.filter((bot) => bot.can_manage), [bots])
  /** 站点源: 水合后读取, 渲染期派生(服务端首帧为空, 与改造前一致) */
  const hydrated = useHydrated()
  const origin = hydrated ? window.location.origin : ''
  const [selectedIdState, setSelectedId] = useState<string | null>(null)
  /** 选中项失效时回落到第一个可管理的 Bot: 渲染期派生, 不用 effect 写回 state */
  const selectedId =
    selectedIdState && manageable.some((bot) => bot.id === selectedIdState)
      ? selectedIdState
      : manageable[0]?.id ?? null
  const [clients, setClients] = useState<BotInboundClient[]>([])
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [scheme, setScheme] = useState<'bearer' | 'api_key' | 'hmac'>('bearer')
  const [issuing, setIssuing] = useState(false)
  const [issued, setIssued] = useState<BotInboundClientIssued | null>(null)
  const loadSeqRef = useRef(0)

  const loadClients = useCallback(async (botId: string) => {
    const seq = ++loadSeqRef.current
    setLoading(true)
    setLoadError(null)
    try {
      const data = await botApi.listInboundClients(botId)
      if (seq !== loadSeqRef.current) return
      setClients(data.clients)
    } catch (error) {
      if (seq !== loadSeqRef.current) return
      setClients([])
      setLoadError(error instanceof Error ? error.message : t('bots.inbound.loadFailed'))
    } finally {
      if (seq === loadSeqRef.current) setLoading(false)
    }
  }, [t])

  useEffect(() => {
    if (!selectedId) {
      deferTask(() => {
        setClients([])
      })
      return
    }
    deferTask(() => {
      setIssued(null)
      void loadClients(selectedId)
    })
  }, [selectedId, loadClients])

  const selected = manageable.find((bot) => bot.id === selectedId) ?? null

  const { refreshing, refresh } = useRefresh(
    useCallback(
      () => (selectedId ? loadClients(selectedId) : Promise.resolve()),
      [selectedId, loadClients],
    ),
  )

  const copy = async (text: string, message = t('bots.inbound.copied')) => {
    try {
      await navigator.clipboard.writeText(text)
      toast.success(message)
    } catch {
      toast.error(t('bots.inbound.copyFailed'))
    }
  }

  const issue = async () => {
    if (!canWrite || !selected || issuing) return
    setIssuing(true)
    try {
      const created = await botApi.issueInboundClient(selected.id, {
        name: name.trim(),
        scheme,
      })
      setIssued(created)
      setName('')
      await loadClients(selected.id)
    } catch (error) {
      toast.error(t('bots.inbound.issueFailed'), {
        description: error instanceof Error ? error.message : t('bots.inbound.tryAgainLater'),
      })
    } finally {
      setIssuing(false)
    }
  }

  const revoke = async (client: BotInboundClient) => {
    if (!canWrite || !selected) return
    try {
      const data = await botApi.revokeInboundClient(selected.id, client.id)
      setClients(data.clients)
      if (issued?.id === client.id) setIssued(null)
      toast.success(t('bots.inbound.revoked'))
    } catch (error) {
      toast.error(t('bots.inbound.revokeFailed'), {
        description: error instanceof Error ? error.message : t('bots.inbound.tryAgainLater'),
      })
    }
  }

  if (manageable.length === 0) {
    return (
      <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
        {t('bots.inbound.noManageable')}
      </div>
    )
  }

  const baseUrl = selected ? buildBotInboundBaseUrl(origin, selected.slug) : ''
  const cardUrl = baseUrl ? `${baseUrl}/.well-known/agent-card.json` : ''
  const sendUrl = baseUrl ? `${baseUrl}/message/send` : ''
  const getUrl = baseUrl ? `${baseUrl}/tasks/get` : ''
  const tokenPlaceholder = '<key_id>.<secret>'

  // 鉴权头随当前选择的凭证类型生成: HMAC 不使用 Bearer,
  // 否则示例会被直接照抄成必然失败的请求。
  const authHeaderBlock = buildInboundAuthHeaderLines(scheme, tokenPlaceholder)
    .join(' \\\n  ')

  const sendExample = `curl -X POST '${sendUrl}' \\
  ${authHeaderBlock} \\
  -H 'Content-Type: application/json' \\
  -d '{"message":{"messageId":"m-1","parts":[{"text":"${t('bots.inbound.exampleMessage')}"}]}}'`
  const pollExample = `curl -X POST '${getUrl}' \\
  ${authHeaderBlock} \\
  -H 'Content-Type: application/json' \\
  -d '{"task_id":"${t('bots.inbound.exampleTaskId')}"}'`

  return (
    <div className="grid gap-4 lg:grid-cols-[220px_1fr]">
      <div className="flex flex-col gap-1">
        {manageable.map((bot) => (
          <button
            key={bot.id}
            type="button"
            onClick={() => setSelectedId(bot.id)}
            className={[
              'flex flex-col items-start gap-0.5 rounded-lg border p-2.5 text-left transition-colors',
              bot.id === selectedId
                ? 'border-primary bg-accent/40'
                : 'border-transparent hover:bg-accent/50',
            ].join(' ')}
          >
            <span className="w-full truncate text-sm font-medium">{bot.name}</span>
            <span className="w-full truncate text-xs text-muted-foreground">{bot.slug}</span>
          </button>
        ))}
      </div>

      {selected && (
        <div className="flex min-w-0 flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <h2 className="truncate text-base font-semibold">
                {t('bots.inbound.title', { name: selected.name })}
              </h2>
              <p className="text-xs text-muted-foreground">
                {t('bots.inbound.description')}
              </p>
            </div>
            <Button
              size="sm"
              variant="ghost"
              className="cursor-pointer"
              disabled={loading || refreshing}
              onClick={() => void refresh()}
            >
              <RefreshIcon spinning={refreshing} className="h-4 w-4" />
              {t('bots.inbound.refresh')}
            </Button>
          </div>

          <section className="rounded-lg border bg-card p-4">
            <h3 className="mb-2 text-sm font-medium">{t('bots.inbound.section.endpoints')}</h3>
            <div className="flex flex-col gap-2 text-xs">
              {[
                { label: 'Agent Card', value: cardUrl },
                { label: t('bots.inbound.endpoint.send'), value: sendUrl },
                { label: t('bots.inbound.endpoint.poll'), value: getUrl },
              ].map((item) => (
                <div key={item.label} className="flex items-center gap-2">
                  <span className="w-20 shrink-0 text-muted-foreground">{item.label}</span>
                  <code className="min-w-0 flex-1 truncate rounded bg-muted px-2 py-1.5">
                    {item.value || '…'}
                  </code>
                  <Button
                    size="icon-xs"
                    variant="ghost"
                    className="shrink-0 cursor-pointer"
                    title={item.value ? t('bots.inbound.copyUrl') : t('bots.inbound.urlUnavailable')}
                    disabled={!item.value}
                    onClick={() => void copy(item.value, t('bots.inbound.urlCopied'))}
                  >
                    <Copy />
                  </Button>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-lg border bg-card p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-medium">{t('bots.inbound.section.credentials')}</h3>
              {canWrite && (
              <div className="flex flex-wrap items-center gap-2">
                <Input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder={t('bots.inbound.namePlaceholder')}
                  className="h-8 w-40"
                  maxLength={128}
                />
                <div className="flex items-center gap-1">
                  {SCHEMES.map((item) => (
                    <Button
                      key={item.value}
                      size="sm"
                      variant={scheme === item.value ? 'secondary' : 'ghost'}
                      className="cursor-pointer"
                      onClick={() => setScheme(item.value)}
                    >
                      {item.label}
                    </Button>
                  ))}
                </div>
                <Button
                  size="sm"
                  className="cursor-pointer"
                  disabled={issuing}
                  onClick={() => void issue()}
                >
                  {issuing ? (
                    <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" />
                  ) : (
                    <KeyRound className="h-4 w-4" />
                  )}
                  {t('bots.inbound.issue')}
                </Button>
              </div>
              )}
            </div>

            {canWrite && issued && (
              <div className="mb-3 rounded-lg border border-primary/40 bg-primary/5 p-3 text-xs">
                <div className="mb-1 font-medium">{t('bots.inbound.issuedOnce')}</div>
                <div className="flex items-center gap-2">
                  <code className="min-w-0 flex-1 break-all rounded bg-background px-2 py-1.5">
                    {issued.secret}
                  </code>
                  <Button
                    size="sm"
                    variant="outline"
                    className="shrink-0 cursor-pointer"
                    onClick={() => void copy(issued.secret, t('bots.inbound.copied'))}
                  >
                    <Copy className="h-3.5 w-3.5" />
                    {t('bots.inbound.copy')}
                  </Button>
                </div>
                <p className="mt-1 text-muted-foreground">
                  {t('bots.inbound.secretHint')}
                </p>
              </div>
            )}

            <RefreshableContent refreshing={refreshing && clients.length > 0}>
            {loading && clients.length === 0 && (
              <p className="text-xs text-muted-foreground">{t('bots.inbound.loading')}</p>
            )}
            {loadError && (
              <p className="text-xs text-destructive">
                {t('bots.inbound.loadError', { error: loadError })}
              </p>
            )}
            {!loading && !loadError && clients.length === 0 && (
              <p className="text-xs text-muted-foreground">
                {t('bots.inbound.empty')}
              </p>
            )}
            {clients.length > 0 && (
              <div className="flex flex-col divide-y">
                {clients.map((client) => {
                  const active = client.status === 'active'
                  return (
                    <div
                      key={client.id}
                      className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-xs"
                    >
                      <Badge variant={active ? 'secondary' : 'outline'}>
                        {active
                          ? t('bots.inbound.status.active')
                          : t('bots.inbound.status.revoked')}
                      </Badge>
                      <span className="font-medium">
                        {SCHEME_LABEL[client.scheme] || client.scheme}
                      </span>
                      <span className="text-muted-foreground">
                        {client.name || t('bots.inbound.unnamed')}
                      </span>
                      <code className="rounded bg-muted px-1.5 py-0.5">
                        key_id: {client.key_id}
                      </code>
                      <span className="text-muted-foreground">
                        {t('bots.inbound.lastUsed', { time: formatTime(client.last_used_at) })}
                      </span>
                      <span className="text-muted-foreground">
                        {t('bots.inbound.createdAt', { time: formatTime(client.created_at) })}
                      </span>
                      {active && canWrite && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="ml-auto cursor-pointer text-destructive hover:text-destructive"
                          onClick={() => void revoke(client)}
                        >
                          <ShieldOff className="h-3.5 w-3.5" />
                          {t('bots.inbound.revoke')}
                        </Button>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
            </RefreshableContent>
          </section>

          <section className="rounded-lg border bg-card p-4">
            <h3 className="mb-2 text-sm font-medium">{t('bots.inbound.section.examples')}</h3>
            <p className="mb-2 text-xs text-muted-foreground">
              {t('bots.inbound.examplesHint', { token: tokenPlaceholder })}
            </p>
            <pre className="overflow-x-auto rounded bg-muted p-3 text-xs leading-relaxed">
              {sendExample}
            </pre>
            <div className="mt-3 mb-1 text-xs text-muted-foreground">
              {t('bots.inbound.pollLabel')}
            </div>
            <pre className="overflow-x-auto rounded bg-muted p-3 text-xs leading-relaxed">
              {pollExample}
            </pre>
          </section>
        </div>
      )}
    </div>
  )
}
