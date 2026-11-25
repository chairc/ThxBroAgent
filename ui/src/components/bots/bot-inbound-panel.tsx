'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Copy, KeyRound, Loader2, RefreshCw, ShieldOff } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  botApi,
  buildBotInboundBaseUrl,
  type AdminBot,
  type BotInboundClient,
  type BotInboundClientIssued,
} from '@/lib/api/bots'
import { buildInboundAuthHeaderLines } from '@/lib/bot-inbound'
import { deferTask } from '@/lib/defer'
import { useHydrated } from '@/hooks/use-hydrated'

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
export function BotInboundPanel({ bots }: { bots: AdminBot[] }) {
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
      setLoadError(error instanceof Error ? error.message : '加载凭证失败')
    } finally {
      if (seq === loadSeqRef.current) setLoading(false)
    }
  }, [])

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

  const copy = async (text: string, message = '已复制') => {
    try {
      await navigator.clipboard.writeText(text)
      toast.success(message)
    } catch {
      toast.error('复制失败，请手动选择文本复制')
    }
  }

  const issue = async () => {
    if (!selected || issuing) return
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
      toast.error('下发凭证失败', {
        description: error instanceof Error ? error.message : '请稍后重试',
      })
    } finally {
      setIssuing(false)
    }
  }

  const revoke = async (client: BotInboundClient) => {
    if (!selected) return
    try {
      const data = await botApi.revokeInboundClient(selected.id, client.id)
      setClients(data.clients)
      if (issued?.id === client.id) setIssued(null)
      toast.success('凭证已吊销')
    } catch (error) {
      toast.error('吊销凭证失败', {
        description: error instanceof Error ? error.message : '请稍后重试',
      })
    }
  }

  if (manageable.length === 0) {
    return (
      <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
        你没有可管理的 Bot。入站凭证只对 Bot 所有者或平台管理员开放；可用 Bot
        仍可在「群聊」页签中参与协作。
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
  -d '{"message":{"messageId":"m-1","parts":[{"text":"你好"}]}}'`
  const pollExample = `curl -X POST '${getUrl}' \\
  ${authHeaderBlock} \\
  -H 'Content-Type: application/json' \\
  -d '{"task_id":"<message/send 返回的 task.id>"}'`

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
              <h2 className="truncate text-base font-semibold">{selected.name} · 入站协议</h2>
              <p className="text-xs text-muted-foreground">
                外部系统通过 A2A 协议调用该 Bot。入站通道由部署开关 A2A_INBOUND_MODE 控制，关闭时下列地址统一返回 404。
              </p>
            </div>
            <Button
              size="sm"
              variant="ghost"
              className="cursor-pointer"
              disabled={loading}
              onClick={() => void loadClients(selected.id)}
            >
              {loading ? (
                <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" />
              ) : (
                <RefreshCw className="h-4 w-4" />
              )}
              刷新凭证
            </Button>
          </div>

          <section className="rounded-lg border bg-card p-4">
            <h3 className="mb-2 text-sm font-medium">对外地址</h3>
            <div className="flex flex-col gap-2 text-xs">
              {[
                { label: 'Agent Card', value: cardUrl },
                { label: '提交任务', value: sendUrl },
                { label: '轮询任务', value: getUrl },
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
                    title={item.value ? '复制地址' : '地址不可用'}
                    disabled={!item.value}
                    onClick={() => void copy(item.value, '地址已复制')}
                  >
                    <Copy />
                  </Button>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-lg border bg-card p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-medium">凭证状态</h3>
              <div className="flex flex-wrap items-center gap-2">
                <Input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="凭证名称（可选）"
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
                  下发凭证
                </Button>
              </div>
            </div>

            {issued && (
              <div className="mb-3 rounded-lg border border-primary/40 bg-primary/5 p-3 text-xs">
                <div className="mb-1 font-medium">凭证已下发，只显示这一次</div>
                <div className="flex items-center gap-2">
                  <code className="min-w-0 flex-1 break-all rounded bg-background px-2 py-1.5">
                    {issued.secret}
                  </code>
                  <Button
                    size="sm"
                    variant="outline"
                    className="shrink-0 cursor-pointer"
                    onClick={() => void copy(issued.secret, '凭证已复制')}
                  >
                    <Copy className="h-3.5 w-3.5" />
                    复制
                  </Button>
                </div>
                <p className="mt-1 text-muted-foreground">
                  关闭提示后无法再次查看；丢失请吊销后重新下发。
                </p>
              </div>
            )}

            {loading && clients.length === 0 && (
              <p className="text-xs text-muted-foreground">加载凭证中...</p>
            )}
            {loadError && (
              <p className="text-xs text-destructive">凭证加载失败：{loadError}</p>
            )}
            {!loading && !loadError && clients.length === 0 && (
              <p className="text-xs text-muted-foreground">
                尚未下发凭证。下发后把 key_id.secret 作为 Bearer 令牌使用。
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
                        {active ? '有效' : '已吊销'}
                      </Badge>
                      <span className="font-medium">
                        {SCHEME_LABEL[client.scheme] || client.scheme}
                      </span>
                      <span className="text-muted-foreground">
                        {client.name || '未命名'}
                      </span>
                      <code className="rounded bg-muted px-1.5 py-0.5">
                        key_id: {client.key_id}
                      </code>
                      <span className="text-muted-foreground">
                        最近使用：{formatTime(client.last_used_at)}
                      </span>
                      <span className="text-muted-foreground">
                        创建：{formatTime(client.created_at)}
                      </span>
                      {active && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="ml-auto cursor-pointer text-destructive hover:text-destructive"
                          onClick={() => void revoke(client)}
                        >
                          <ShieldOff className="h-3.5 w-3.5" />
                          吊销
                        </Button>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </section>

          <section className="rounded-lg border bg-card p-4">
            <h3 className="mb-2 text-sm font-medium">调用示例</h3>
            <p className="mb-2 text-xs text-muted-foreground">
              示例按上方当前选择的凭证类型生成。Bearer：Authorization: Bearer {tokenPlaceholder}；
              API Key：X-API-Key: {tokenPlaceholder}；
              HMAC：X-A2A-Key-Id / X-A2A-Signature / X-A2A-Timestamp（签名串 timestamp.METHOD.path.sha256(body)，密钥为 sha256(secret)）。
            </p>
            <pre className="overflow-x-auto rounded bg-muted p-3 text-xs leading-relaxed">
              {sendExample}
            </pre>
            <div className="mt-3 mb-1 text-xs text-muted-foreground">轮询任务：</div>
            <pre className="overflow-x-auto rounded bg-muted p-3 text-xs leading-relaxed">
              {pollExample}
            </pre>
          </section>
        </div>
      )}
    </div>
  )
}
