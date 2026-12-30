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
import { KeyRound, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  botApi,
  type AdminBot,
  type BotInboundClient,
  type BotInboundClientIssued,
} from '@/lib/api/bots'
import { buildInboundAuthHeaderLines } from '@/lib/bots/bot-inbound'
import { deferTask } from '@/lib/ui/defer'
import { useHydrated } from '@/hooks/use-hydrated'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import {
  BotInboundClientsView,
  BotInboundEndpointsSection,
  BotInboundExamplesSection,
  BotInboundIssuedSecret,
  buildInboundEndpointUrls,
} from './bot-inbound-sections'

const SCHEMES = [
  { value: 'bearer', label: 'Bearer' },
  { value: 'api_key', label: 'API Key' },
  { value: 'hmac', label: 'HMAC' },
] as const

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

  const { cardUrl, sendUrl, getUrl } = buildInboundEndpointUrls(
    origin,
    selected?.slug ?? null,
  )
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

          <BotInboundEndpointsSection
            cardUrl={cardUrl}
            sendUrl={sendUrl}
            getUrl={getUrl}
            onCopy={(value) => void copy(value, t('bots.inbound.urlCopied'))}
          />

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

            <BotInboundIssuedSecret
              canWrite={canWrite}
              issued={issued}
              onCopy={(secret) => void copy(secret)}
            />

            <BotInboundClientsView
              refreshing={refreshing}
              loading={loading}
              loadError={loadError}
              clients={clients}
              canWrite={canWrite}
              onRevoke={(client) => void revoke(client)}
            />
          </section>

          <BotInboundExamplesSection
            tokenPlaceholder={tokenPlaceholder}
            sendExample={sendExample}
            pollExample={pollExample}
          />
        </div>
      )}
    </div>
  )
}
