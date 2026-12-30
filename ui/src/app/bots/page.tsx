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

import { useCallback, useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { Users } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { AssetNoPermission, AssetReadonlyHint } from '@/components/asset-permission-gate'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { useUiFeatures } from '@/hooks/use-ui-features'
import { useHydrated } from '@/hooks/use-hydrated'
import { useRefresh } from '@/hooks/use-refresh'
import { deferTask } from '@/lib/ui/defer'
import { botApi, botGroupApi, type AdminBot } from '@/lib/api/bots'
import { ApiError } from '@/lib/api/fetch'
import { useMotion } from '@/providers/motion-provider'
import { useI18n } from '@/i18n/provider'
import { BotGroupTabContent, BotInboundTabContent } from './bot-tab-content'

/** U6 首次使用引导关闭状态（localStorage 记忆，避免每次进入都出现） */
const GUIDE_DISMISSED_KEY = 'bots-discovery-guide-dismissed'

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
  const { t } = useI18n()
  // U6: 开关关闭时保持改动前行为（无页签、无引导）
  const uiFeatures = useUiFeatures()
  const { canRead, canWrite } = useAssetPermission('asset.bot.read', 'asset.bot.write')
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
    if (!canRead) return
    const seq = ++loadSeqRef.current
    setLoading(true)
    try {
      const data = await botApi.listBots({ scope: 'usable' })
      if (seq !== loadSeqRef.current) return
      setBots(data.bots)
      setDisabled(false)
    } catch (error) {
      if (seq !== loadSeqRef.current) return
      // 注册表/运行时开关关闭时后端按不存在返回 404(按结构化 code 判定, 不解析文案)
      if (error instanceof ApiError && error.code === 404) {
        setDisabled(true)
      } else {
        const message = error instanceof Error ? error.message : ''
        toast.error(t('bots.page.toast.loadFailed'), {
          description: message || t('bots.page.retryLater'),
        })
      }
      setBots([])
    } finally {
      if (seq === loadSeqRef.current) setLoading(false)
    }
  }, [canRead, t])

  useEffect(() => {
    if (!canRead) return undefined
    deferTask(loadBots)
    return () => {
      loadSeqRef.current += 1
    }
  }, [loadBots, canRead])

  const { refreshing, refresh } = useRefresh(loadBots)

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
    if (!canWrite) return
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
    if (!canWrite || selected.length < 2 || creating) return
    setCreating(true)
    try {
      const group = await botGroupApi.createGroup({
        member_bot_ids: selected,
        coordinator_bot_id: coordinator ?? selected[0],
      })
      toast.success(t('bots.page.toast.created'))
      router.push(`/sessions/${group.session_id}`)
    } catch (error) {
      const message = error instanceof Error ? error.message : ''
      if (error instanceof ApiError && error.code === 404) {
        setDisabled(true)
      }
      toast.error(t('bots.page.toast.createFailed'), {
        description: message || t('bots.page.retryLater'),
      })
    } finally {
      setCreating(false)
    }
  }

  if (!canRead) {
    return <AssetNoPermission />
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between border-b px-4 py-3">
        <div className="flex min-w-0 items-center gap-4">
          <h1 className="flex min-h-7 items-center gap-2 text-xl font-semibold">
            <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS} />
            Bot
          </h1>
          {showDiscovery && (
            <div className="flex items-center gap-1" role="tablist" aria-label={t('bots.page.tabAria')}>
              {[
                { key: 'group', label: t('bots.page.tab.group') },
                { key: 'inbound', label: t('bots.page.tab.inbound') },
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
            title={refreshing ? t('bots.page.refreshing') : t('bots.page.refresh')}
            disabled={loading || refreshing}
            onClick={() => void refresh()}
          >
            <RefreshIcon spinning={refreshing} />
          </Button>
          {tab === 'group' && canWrite && (
            <Button
              size="sm"
              className="cursor-pointer"
              disabled={selected.length < 2 || creating}
              onClick={() => void createGroup()}
            >
              <Users className="h-4 w-4" />
              {creating ? t('bots.page.creating') : t('bots.page.createGroup', { count: selected.length })}
            </Button>
          )}
        </div>
      </div>

      {!canWrite && <AssetReadonlyHint className="mx-4 mt-3" />}

      <RefreshableContent
        refreshing={refreshing && bots.length > 0}
        className="min-h-0 flex-1"
        contentClassName="h-full overflow-y-auto p-4"
      >
        {showDiscovery && tab === 'inbound' ? (
          <BotInboundTabContent
            bots={bots}
            loading={loading}
            disabled={disabled}
            canWrite={canWrite}
          />
        ) : (
          <BotGroupTabContent
            bots={bots}
            loading={loading}
            disabled={disabled}
            canWrite={canWrite}
            selected={selected}
            coordinator={coordinator}
            motionEnabled={motionEnabled}
            guideVisible={guideVisible}
            onDismissGuide={dismissGuide}
            onToggle={toggle}
          />
        )}
      </RefreshableContent>
    </div>
  )
}
