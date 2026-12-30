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
 * Bot 入站协议面板的展示分区与状态分派
 *
 * 承载端点地址、凭证明文一次性提示、凭证列表状态（加载 / 失败 / 空 / 列表）
 * 与调用示例等纯展示视图，以及入站地址派生与时间格式化纯函数；
 * 数据请求、凭证签发与吊销状态仍由 BotInboundPanel 持有。
 */

import { Copy, ShieldOff } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import {
  buildBotInboundBaseUrl,
  type BotInboundClient,
  type BotInboundClientIssued,
} from '@/lib/api/bots'
import { useI18n } from '@/i18n/provider'

const SCHEME_LABEL: Record<string, string> = {
  bearer: 'Bearer',
  api_key: 'API Key',
  hmac: 'HMAC',
}

/** 入站对外地址集合 */
export type BotInboundEndpointUrls = {
  cardUrl: string
  sendUrl: string
  getUrl: string
}

/**
 * 派生 Bot 入站对外地址
 *
 * Args:
 *   origin: 站点源，水合前为空串
 *   slug: 选中 Bot 的 slug；未选中时为 null
 *
 * Returns:
 *   Agent Card、消息提交与任务轮询地址；未选中或站点源为空时均为空串
 */
export function buildInboundEndpointUrls(
  origin: string,
  slug: string | null,
): BotInboundEndpointUrls {
  const baseUrl = slug === null ? '' : buildBotInboundBaseUrl(origin, slug)
  return {
    cardUrl: baseUrl ? `${baseUrl}/.well-known/agent-card.json` : '',
    sendUrl: baseUrl ? `${baseUrl}/message/send` : '',
    getUrl: baseUrl ? `${baseUrl}/tasks/get` : '',
  }
}

/**
 * 格式化入站凭证时间
 *
 * Args:
 *   value: 服务端返回的时间字符串或 null
 *
 * Returns:
 *   可读时间；空值返回破折号，非法时间原样返回
 */
export function formatInboundTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

type BotInboundEndpointsSectionProps = {
  cardUrl: string
  sendUrl: string
  getUrl: string
  onCopy: (url: string) => void
}

/** 入站对外地址分区：展示三个地址并支持逐个复制 */
export function BotInboundEndpointsSection({
  cardUrl,
  sendUrl,
  getUrl,
  onCopy,
}: BotInboundEndpointsSectionProps) {
  const { t } = useI18n()
  return (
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
              onClick={() => onCopy(item.value)}
            >
              <Copy />
            </Button>
          </div>
        ))}
      </div>
    </section>
  )
}

type BotInboundIssuedSecretProps = {
  canWrite: boolean
  issued: BotInboundClientIssued | null
  onCopy: (secret: string) => void
}

/** 一次性凭证明文提示：仅在有写权限且刚下发成功时展示 */
export function BotInboundIssuedSecret({
  canWrite,
  issued,
  onCopy,
}: BotInboundIssuedSecretProps) {
  const { t } = useI18n()
  if (!canWrite || !issued) return null
  return (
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
          onClick={() => onCopy(issued.secret)}
        >
          <Copy className="h-3.5 w-3.5" />
          {t('bots.inbound.copy')}
        </Button>
      </div>
      <p className="mt-1 text-muted-foreground">
        {t('bots.inbound.secretHint')}
      </p>
    </div>
  )
}

type BotInboundClientsViewProps = {
  refreshing: boolean
  loading: boolean
  loadError: string | null
  clients: BotInboundClient[]
  canWrite: boolean
  onRevoke: (client: BotInboundClient) => void
}

/** 凭证列表状态分派：加载 / 失败 / 空列表 / 凭证行 */
export function BotInboundClientsView({
  refreshing,
  loading,
  loadError,
  clients,
  canWrite,
  onRevoke,
}: BotInboundClientsViewProps) {
  const { t } = useI18n()
  return (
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
                  {t('bots.inbound.lastUsed', { time: formatInboundTime(client.last_used_at) })}
                </span>
                <span className="text-muted-foreground">
                  {t('bots.inbound.createdAt', { time: formatInboundTime(client.created_at) })}
                </span>
                {active && canWrite && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="ml-auto cursor-pointer text-destructive hover:text-destructive"
                    onClick={() => onRevoke(client)}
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
  )
}

type BotInboundExamplesSectionProps = {
  tokenPlaceholder: string
  sendExample: string
  pollExample: string
}

/** 调用示例分区：展示提交任务与轮询任务两段 curl 示例 */
export function BotInboundExamplesSection({
  tokenPlaceholder,
  sendExample,
  pollExample,
}: BotInboundExamplesSectionProps) {
  const { t } = useI18n()
  return (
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
  )
}
