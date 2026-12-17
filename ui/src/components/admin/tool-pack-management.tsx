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
import { toast } from 'sonner'
import { Package } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { adminApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type {
  AdminToolLoadingStatus,
  AdminToolPack,
  AdminToolPackTool,
} from '@/lib/api/types'

/**
 * 效果分级展示(与后端 tool_effect 分级对齐,审批拦截权威值)
 */
const EFFECT_META: Record<AdminToolPackTool['effect'], { label: MessageKey; tone: string }> = {
  read: { label: 'admin.integrations.toolPacks.effect.read', tone: 'bg-success-500/10 text-success-600' },
  write: { label: 'admin.integrations.toolPacks.effect.write', tone: 'bg-warning-500/10 text-warning-600' },
  dangerous: { label: 'admin.integrations.toolPacks.effect.dangerous', tone: 'bg-destructive-500/10 text-destructive-600' },
}

/**
 * 适用环境展示(工具级路由元数据)
 */
const ENV_META: Record<AdminToolPack['environment'], MessageKey> = {
  local: 'admin.integrations.toolPacks.env.local',
  cloud: 'admin.integrations.toolPacks.env.cloud',
  both: 'admin.integrations.toolPacks.env.both',
}

function ToolEffectBadge({ effect }: { effect: AdminToolPackTool['effect'] }) {
  const { t } = useI18n()
  const meta = EFFECT_META[effect]
  return <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${meta.tone}`}>{t(meta.label)}</span>
}

function ToolPackCard({ pack, index }: { pack: AdminToolPack; index: number }) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  return (
    <div
      className={cn('rounded-lg border bg-card p-4 space-y-3', motionEnabled && 'motion-list-item')}
      style={
        motionEnabled
          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
          : undefined
      }
    >
      {/* 包头: 展示名+版本+环境+效果声明+注入方式 */}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <Package className="h-4 w-4 text-muted-foreground shrink-0" />
            <span className="font-medium">{pack.display_name}</span>
            <Badge variant="outline" className="text-xs">{pack.name}</Badge>
            <Badge variant="outline" className="text-xs">v{pack.version}</Badge>
            {pack.optional && (
              <span className="text-xs px-1.5 py-0.5 rounded bg-info-500/10 text-info-600 font-medium">
                {t('admin.integrations.toolPacks.optionalBadge')}
              </span>
            )}
            {pack.dynamic_manifest && (
              <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground font-medium">
                {t('admin.integrations.toolPacks.dynamicBadge')}
              </span>
            )}
          </div>
          <p className="text-sm text-muted-foreground mt-1">{pack.description}</p>
        </div>
        <div className="flex flex-col items-end gap-1 shrink-0">
          <span className="text-xs text-muted-foreground">{t(ENV_META[pack.environment])}</span>
          <div className="flex items-center gap-1">
            <span className="text-xs text-muted-foreground">
              {t('admin.integrations.toolPacks.declaredLabel')}
            </span>
            <ToolEffectBadge effect={pack.declared_effect} />
          </div>
        </div>
      </div>

      {/* 效果声明联动警示: 实际分级高于包声明的工具(声明滞后提示,不影响审批拦截) */}
      {pack.effect_warnings.length > 0 && (
        <div className="text-xs rounded bg-warning-500/10 text-warning-700 px-2 py-1.5">
          {t('admin.integrations.toolPacks.declaredWarning', {
            tools: pack.effect_warnings.join(
              t('admin.integrations.toolPacks.warningSeparator'),
            ),
          })}
        </div>
      )}

      {/* 工具清单: 动态清单包(MCP)运行时发现,静态不枚举 */}
      {pack.dynamic_manifest ? (
        <p className="text-xs text-muted-foreground">
          {t('admin.integrations.toolPacks.dynamicManifestHint')}
        </p>
      ) : (
        <details className="group">
          <summary className="text-xs text-muted-foreground cursor-pointer select-none hover:text-foreground">
            {t('admin.integrations.toolPacks.toolsSummary', { count: pack.tools.length })}
            <span className="ml-1 group-open:hidden">
              {t('admin.integrations.toolPacks.expandHint')}
            </span>
          </summary>
          <ul className={cn('mt-2 space-y-1.5', motionEnabled && 'motion-fade-up')}>
            {pack.tools.map((tool, toolIndex) => (
              <li
                key={tool.name}
                className={cn('flex items-start gap-2 text-sm', motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(toolIndex, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <code className="text-xs bg-muted px-1 py-0.5 rounded shrink-0 mt-0.5">{tool.name}</code>
                <ToolEffectBadge effect={tool.effect} />
                <span className="text-muted-foreground text-xs leading-5 min-w-0">{tool.description}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

/**
 * 工具包管理视图(S3插件化): 内置工具包注册层描述符可视化
 *
 * 只读视图——描述符仅注册层元数据(名称/版本/适用环境/效果声明/工具清单),
 * 工具协议与执行器零改动;清单经类级@tool自省静态派生零漂移,
 * 为后续技能市场与第三方工具包接入铺路(描述符+审计白名单模式)。
 */
export function ToolPackManagement() {
  const { t } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.tools.read')
  const [packs, setPacks] = useState<AdminToolPack[]>([])
  const [status, setStatus] = useState<AdminToolLoadingStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (!canRead) {
      setLoading(false)
      return
    }
    try {
      setLoading(true)
      setError(null)
      const [data, loadingStatus] = await Promise.all([
        adminApi.listToolPacks(),
        // 状态是附加观测：失败不影响工具包清单展示
        adminApi.getToolLoadingStatus().catch(() => null),
      ])
      setPacks(data.packs || [])
      setStatus(loadingStatus)
    } catch (e) {
      const message = e instanceof Error ? e.message : t('admin.integrations.toolPacks.loadFailed')
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }, [canRead, t])

  useEffect(() => {
    if (!canRead) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 首次挂载拉取描述符清单
    load()
  }, [canRead, load])

  const { refreshing, refresh } = useRefresh(load)

  const corePacks = packs.filter((p) => !p.optional)
  const optionalPacks = packs.filter((p) => p.optional)

  if (!canRead) {
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">
          {t('admin.integrations.toolPacks.headerDescription')}
        </p>
        <p className="py-12 text-center text-sm text-muted-foreground">
          {t('admin.integrations.toolPacks.noReadPermission')}
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {/* 工具栏: 说明+刷新 */}
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          {t('admin.integrations.toolPacks.headerDescription')}
        </p>
        <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading || refreshing}>
          <RefreshIcon spinning={refreshing} className="size-3.5" />
          {t('admin.integrations.common.refresh')}
        </Button>
      </div>

      {/* U7 加载模式观测: 当前装载工具数 + 按组切换结果 + 降级原因 */}
      {status && (
        <div className="rounded-lg border bg-card p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">
              {t('admin.integrations.toolPacks.loadingStatusTitle')}
            </span>
            <Badge variant={status.mode === 'full' ? 'secondary' : 'default'}>{status.mode}</Badge>
            <span className="text-muted-foreground">
              {t('admin.integrations.toolPacks.loadedSummary', {
                tools: status.total_tools,
                packs: Object.keys(status.loaded_packs).length,
              })}
            </span>
            <span className="text-xs text-muted-foreground">
              {status.source === 'runtime'
                ? t('admin.integrations.toolPacks.sourceRuntime')
                : t('admin.integrations.toolPacks.sourceConfig')}
            </span>
          </div>
          {status.degraded_reason && (
            <p className="mt-1 text-xs text-warning-600">
              {t('admin.integrations.toolPacks.degraded', { reason: status.degraded_reason })}
            </p>
          )}
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
            {Object.entries(status.loaded_packs).map(([packName, count]) => (
              <span key={packName} className="rounded bg-muted px-1.5 py-0.5">
                {packName} · {count}
              </span>
            ))}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            {t('admin.integrations.toolPacks.groupSwitchHint')}
          </p>
        </div>
      )}

      <RefreshableContent refreshing={refreshing && packs.length > 0}>
        {loading && packs.length === 0 ? (
          <p className={cn('py-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
            {t('admin.integrations.toolPacks.loading')}
          </p>
        ) : error && packs.length === 0 ? (
          <div className={cn('flex flex-col items-center gap-2 py-8 text-sm text-destructive', motionEnabled && 'motion-fade-up')}>
            <p>{error}</p>
            <Button variant="outline" size="sm" className="cursor-pointer" onClick={() => void load()}>
              {t('common.retry')}
            </Button>
          </div>
        ) : packs.length === 0 ? (
          <p className={cn('py-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
            {t('admin.integrations.toolPacks.empty')}
          </p>
        ) : (
          <div className="space-y-6">
            <section className="space-y-3">
              <h3 className="text-sm font-medium text-muted-foreground">
                {t('admin.integrations.toolPacks.coreSection', { count: corePacks.length })}
              </h3>
              <div className={cn('grid gap-3 lg:grid-cols-2', motionEnabled && 'motion-fade-up')}>
                {corePacks.map((pack, index) => (
                  <ToolPackCard key={pack.name} pack={pack} index={index} />
                ))}
              </div>
            </section>
            <section className="space-y-3">
              <h3 className="text-sm font-medium text-muted-foreground">
                {t('admin.integrations.toolPacks.optionalSection', { count: optionalPacks.length })}
              </h3>
              <div className={cn('grid gap-3 lg:grid-cols-2', motionEnabled && 'motion-fade-up')}>
                {optionalPacks.map((pack, index) => (
                  <ToolPackCard key={pack.name} pack={pack} index={index} />
                ))}
              </div>
            </section>
          </div>
        )}
      </RefreshableContent>
    </div>
  )
}
