'use client'

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { useRouter } from 'next/navigation'
import { Bot, Check, RefreshCw, Users, X } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { BotInboundPanel } from '@/components/bots/bot-inbound-panel'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useHydrated } from '@/hooks/use-hydrated'
import { deferTask } from '@/lib/defer'
import { botApi, botGroupApi, type AdminBot } from '@/lib/api/bots'
import { useMotion } from '@/providers/motion-provider'

/** U6 首次使用引导关闭状态（localStorage 记忆，避免每次进入都出现） */
const GUIDE_DISMISSED_KEY = 'bots-discovery-guide-dismissed'

/** 可用 Bot：启用且存在已发布版本（与后端群聊创建校验一致） */
function isUsable(bot: AdminBot): boolean {
  return bot.status === 'active' && bot.version_status === 'published'
}

/**
 * Bot 群聊创建入口（U5）
 *
 * 复用既有 Bot 目录与会话页，不另起群聊管理体系：
 * 勾选 ≥2 个可用 Bot → 创建群会话 → 跳转 /sessions/{id}。
 * 开关由后端控制：BOT_RUNTIME_MODE=off 时接口 404，本页展示未启用提示。
 */
export default function BotGroupPage() {
  const router = useRouter()
  const { enabled: motionEnabled } = useMotion()
  // U6: 开关关闭时保持改动前行为（无页签、无引导）
  const uiFeatures = useUiFeatures()
  const showDiscovery = uiFeatures.discovery_guide
  const [tab, setTab] = useState<'group' | 'inbound'>('group')
  const [bots, setBots] = useState<AdminBot[]>([])
  const [loading, setLoading] = useState(true)
  const [disabled, setDisabled] = useState(false)
  const [selected, setSelected] = useState<string[]>([])
  const [creating, setCreating] = useState(false)
  const [coordinator, setCoordinator] = useState<string | null>(null)
  const loadSeqRef = useRef(0)

  const loadBots = useCallback(async () => {
    const seq = ++loadSeqRef.current
    setLoading(true)
    try {
      const data = await botApi.listBots({ scope: 'usable' })
      if (seq !== loadSeqRef.current) return
      setBots(data.bots)
      setDisabled(false)
    } catch (error) {
      if (seq !== loadSeqRef.current) return
      // 注册表/运行时开关关闭时后端按不存在返回 404
      const message = error instanceof Error ? error.message : ''
      if (message.includes('404') || message.includes('未启用')) {
        setDisabled(true)
      } else {
        toast.error('加载 Bot 目录失败', {
          description: message || '请稍后重试',
        })
      }
      setBots([])
    } finally {
      if (seq === loadSeqRef.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(loadBots)
    return () => {
      loadSeqRef.current += 1
    }
  }, [loadBots])

  // U6 引导：水合后按本地关闭状态派生可见性，不用 effect 同步
  const hydrated = useHydrated()
  const [guideDismissed, setGuideDismissed] = useState(() => {
    if (typeof window === 'undefined') return false
    try {
      return window.localStorage.getItem(GUIDE_DISMISSED_KEY) === '1'
    } catch {
      return false
    }
  })
  const guideVisible = showDiscovery && hydrated && !guideDismissed

  const dismissGuide = () => {
    setGuideDismissed(true)
    try {
      window.localStorage.setItem(GUIDE_DISMISSED_KEY, '1')
    } catch {
      // 隐私模式下写入失败：本次隐藏即可，不打扰用户
    }
  }

  const toggle = (botId: string) => {
    setSelected((prev) => {
      const next = prev.includes(botId)
        ? prev.filter((id) => id !== botId)
        : [...prev, botId]
      // 取消协调者时回落为第一个仍被选中的 Bot
      setCoordinator((current) =>
        current && next.includes(current) ? current : next[0] ?? null,
      )
      return next
    })
  }

  const createGroup = async () => {
    if (selected.length < 2 || creating) return
    setCreating(true)
    try {
      const group = await botGroupApi.createGroup({
        member_bot_ids: selected,
        coordinator_bot_id: coordinator ?? selected[0],
      })
      toast.success('群聊已创建')
      router.push(`/sessions/${group.session_id}`)
    } catch (error) {
      const message = error instanceof Error ? error.message : ''
      if (message.includes('404') || message.includes('未启用')) {
        setDisabled(true)
      }
      toast.error('创建群聊失败', {
        description: message || '请稍后重试',
      })
    } finally {
      setCreating(false)
    }
  }

  const usableCount = bots.filter(isUsable).length

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between border-b px-4 py-3">
        <div className="flex min-w-0 items-center gap-4">
          <h1 className="flex min-h-7 items-center gap-2 text-xl font-semibold">
            <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS} />
            Bot
          </h1>
          {showDiscovery && (
            <div className="flex items-center gap-1" role="tablist" aria-label="Bot 能力">
              {[
                { key: 'group', label: '群聊' },
                { key: 'inbound', label: '入站协议' },
              ].map((item) => (
                <button
                  key={item.key}
                  type="button"
                  role="tab"
                  aria-selected={tab === item.key}
                  onClick={() => setTab(item.key as 'group' | 'inbound')}
                  className={[
                    'rounded-md px-3 py-1.5 text-sm transition-colors cursor-pointer',
                    tab === item.key
                      ? 'bg-accent font-medium text-accent-foreground'
                      : 'text-muted-foreground hover:bg-accent/50 hover:text-foreground',
                  ].join(' ')}
                >
                  {item.label}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="icon-xs"
            variant="ghost"
            className="cursor-pointer"
            title={loading ? '刷新中' : '刷新'}
            disabled={loading}
            onClick={() => void loadBots()}
          >
            <RefreshCw className={loading ? 'animate-spin motion-reduce:animate-none' : ''} />
          </Button>
          {tab === 'group' && (
            <Button
              size="sm"
              className="cursor-pointer"
              disabled={selected.length < 2 || creating}
              onClick={() => void createGroup()}
            >
              <Users className="h-4 w-4" />
              {creating ? '创建中...' : `创建群聊（${selected.length}）`}
            </Button>
          )}
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {showDiscovery && tab === 'inbound' ? (
          <>
            {disabled && (
              <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
                Bot 能力未启用。请联系管理员开启 Bot 注册表与运行时开关后重试。
              </div>
            )}
            {!disabled && loading && bots.length === 0 && (
              <p className="text-sm text-muted-foreground">加载中...</p>
            )}
            {!disabled && !loading && bots.length === 0 && (
              <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
                暂无可用 Bot。请先在 Bot 管理中创建并发布 Bot 版本。
              </div>
            )}
            {!disabled && bots.length > 0 && <BotInboundPanel bots={bots} />}
          </>
        ) : (
          <>
        {guideVisible && (
          <div className="mb-4 flex items-start gap-2 rounded-lg border bg-muted/30 p-3 text-sm">
            <div className="min-w-0 flex-1">
              <div className="font-medium">Bot 能力速览</div>
              <p className="mt-0.5 text-xs text-muted-foreground">
                任意页面按 Alt+B 可回到这里：勾选 2 个以上 Bot 创建群聊；
                「入站协议」页签查看 Bot 对外地址、凭证状态与调用示例；
                「例程」在左侧「自动化任务」页的「例程」标签下。
              </p>
            </div>
            <Button
              size="icon-xs"
              variant="ghost"
              className="shrink-0 cursor-pointer"
              title="不再显示"
              onClick={dismissGuide}
            >
              <X />
            </Button>
          </div>
        )}

        <p className="mb-4 text-sm text-muted-foreground">
          勾选 2 个及以上可用 Bot 创建群聊；首个勾选的 Bot 作为协调者，负责分派任务与汇总结果。
        </p>

        {disabled && (
          <div className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
            Bot 群聊未启用。请联系管理员开启 Bot 运行时开关后重试。
          </div>
        )}

        {!disabled && loading && bots.length === 0 && (
          <p className="text-sm text-muted-foreground">加载中...</p>
        )}

        {!disabled && !loading && bots.length === 0 && (
          <div className={`rounded-lg border border-dashed p-6 text-sm text-muted-foreground${motionEnabled ? ' motion-fade-up' : ''}`}>
            暂无可用的 Bot。请先在 Bot 管理中创建并发布 Bot 版本。
          </div>
        )}

        {!disabled && bots.length > 0 && (
          <>
            <div className="mb-2 text-xs text-muted-foreground">
              可用 {usableCount} / {bots.length}
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {bots.map((bot, index) => {
                const usable = isUsable(bot)
                const checked = selected.includes(bot.id)
                const isCoordinator = coordinator === bot.id && checked
                return (
                  <button
                    key={bot.id}
                    type="button"
                    disabled={!usable}
                    onClick={() => toggle(bot.id)}
                    className={`${[
                      'flex flex-col gap-2 rounded-lg border p-3 text-left transition-colors',
                      usable
                        ? 'cursor-pointer hover:bg-accent/50'
                        : 'cursor-not-allowed opacity-60',
                      checked ? 'border-primary bg-accent/40' : 'bg-card',
                    ].join(' ')}${motionEnabled ? ' motion-list-item' : ''}`}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-muted">
                          <Bot className="h-4 w-4" />
                        </span>
                        <div className="min-w-0">
                          <div className="truncate text-sm font-medium">{bot.name}</div>
                          <div className="truncate text-xs text-muted-foreground">
                            {bot.slug}
                          </div>
                        </div>
                      </div>
                      <span
                        className={[
                          'flex h-5 w-5 shrink-0 items-center justify-center rounded border',
                          checked
                            ? 'border-primary bg-primary text-primary-foreground'
                            : 'border-muted-foreground/30',
                        ].join(' ')}
                        aria-hidden
                      >
                        {checked && <Check className="h-3.5 w-3.5" />}
                      </span>
                    </div>
                    <p className="line-clamp-2 min-h-8 text-xs text-muted-foreground">
                      {bot.description || '暂无描述'}
                    </p>
                    <div className="flex items-center gap-2">
                      {usable ? (
                        <Badge variant="secondary">可用</Badge>
                      ) : (
                        <Badge variant="outline">不可用</Badge>
                      )}
                      {isCoordinator && <Badge>协调者</Badge>}
                    </div>
                  </button>
                )
              })}
            </div>
          </>
        )}
          </>
        )}
      </div>
    </div>
  )
}
