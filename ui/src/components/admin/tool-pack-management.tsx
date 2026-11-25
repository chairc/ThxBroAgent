'use client'

import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Package, RefreshCw } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { adminApi } from '@/lib/api'
import type {
  AdminToolLoadingStatus,
  AdminToolPack,
  AdminToolPackTool,
} from '@/lib/api/types'

/**
 * 效果分级展示(与后端 tool_effect 分级对齐,审批拦截权威值)
 */
const EFFECT_META: Record<AdminToolPackTool['effect'], { label: string; tone: string }> = {
  read: { label: '只读', tone: 'bg-emerald-500/10 text-emerald-600' },
  write: { label: '常规写', tone: 'bg-amber-500/10 text-amber-600' },
  dangerous: { label: '高危', tone: 'bg-red-500/10 text-red-600' },
}

/**
 * 适用环境展示(工具级路由元数据)
 */
const ENV_META: Record<AdminToolPack['environment'], string> = {
  local: '用户本机',
  cloud: '云端沙箱',
  both: '跨端',
}

function ToolEffectBadge({ effect }: { effect: AdminToolPackTool['effect'] }) {
  const meta = EFFECT_META[effect]
  return <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${meta.tone}`}>{meta.label}</span>
}

function ToolPackCard({ pack }: { pack: AdminToolPack }) {
  return (
    <div className="rounded-lg border bg-card p-4 space-y-3">
      {/* 包头: 展示名+版本+环境+效果声明+注入方式 */}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <Package className="h-4 w-4 text-muted-foreground shrink-0" />
            <span className="font-medium">{pack.display_name}</span>
            <Badge variant="outline" className="text-xs">{pack.name}</Badge>
            <Badge variant="outline" className="text-xs">v{pack.version}</Badge>
            {pack.optional && (
              <span className="text-xs px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-600 font-medium">按需注入</span>
            )}
            {pack.dynamic_manifest && (
              <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground font-medium">动态清单</span>
            )}
          </div>
          <p className="text-sm text-muted-foreground mt-1">{pack.description}</p>
        </div>
        <div className="flex flex-col items-end gap-1 shrink-0">
          <span className="text-xs text-muted-foreground">{ENV_META[pack.environment]}</span>
          <div className="flex items-center gap-1">
            <span className="text-xs text-muted-foreground">声明</span>
            <ToolEffectBadge effect={pack.declared_effect} />
          </div>
        </div>
      </div>

      {/* 效果声明联动警示: 实际分级高于包声明的工具(声明滞后提示,不影响审批拦截) */}
      {pack.effect_warnings.length > 0 && (
        <div className="text-xs rounded bg-amber-500/10 text-amber-700 px-2 py-1.5">
          声明联动警示: {pack.effect_warnings.join('、')} 实际分级高于包声明(审批拦截以逐工具分级为准)
        </div>
      )}

      {/* 工具清单: 动态清单包(MCP)运行时发现,静态不枚举 */}
      {pack.dynamic_manifest ? (
        <p className="text-xs text-muted-foreground">
          工具清单运行时从已配置 MCP 服务器发现(数量随配置变化),详见「MCP 管理」各服务工具。
        </p>
      ) : (
        <details className="group">
          <summary className="text-xs text-muted-foreground cursor-pointer select-none hover:text-foreground">
            工具清单({pack.tools.length} 项)
            <span className="ml-1 group-open:hidden">· 点击展开</span>
          </summary>
          <ul className="mt-2 space-y-1.5">
            {pack.tools.map((tool) => (
              <li key={tool.name} className="flex items-start gap-2 text-sm">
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
  const [packs, setPacks] = useState<AdminToolPack[]>([])
  const [status, setStatus] = useState<AdminToolLoadingStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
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
      const message = e instanceof Error ? e.message : '加载工具包列表失败'
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 首次挂载拉取描述符清单
    load()
  }, [load])

  const corePacks = packs.filter((p) => !p.optional)
  const optionalPacks = packs.filter((p) => p.optional)

  return (
    <div className="space-y-4">
      {/* 工具栏: 说明+刷新 */}
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          内置工具包注册层元数据(协议零改动),清单静态派生零漂移
        </p>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className={`size-3.5 ${loading ? 'animate-spin motion-reduce:animate-none' : ''}`} />
          刷新
        </Button>
      </div>

      {/* U7 加载模式观测: 当前装载工具数 + 按组切换结果 + 降级原因 */}
      {status && (
        <div className="rounded-lg border bg-card p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">工具加载</span>
            <Badge variant={status.mode === 'full' ? 'secondary' : 'default'}>{status.mode}</Badge>
            <span className="text-muted-foreground">
              当前装载 {status.total_tools} 个工具 · {Object.keys(status.loaded_packs).length} 个工具包
            </span>
            <span className="text-xs text-muted-foreground">
              （{status.source === 'runtime' ? '本副本最近一次真实装配' : '按配置推导，尚未运行任务'}）
            </span>
          </div>
          {status.degraded_reason && (
            <p className="mt-1 text-xs text-amber-600">已降级：{status.degraded_reason}</p>
          )}
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
            {Object.entries(status.loaded_packs).map(([packName, count]) => (
              <span key={packName} className="rounded bg-muted px-1.5 py-0.5">
                {packName} · {count}
              </span>
            ))}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            按组切换：config.yaml 的 tool_loading.mode=group + groups，或环境变量
            TOOL_LOADING_MODE/TOOL_LOADING_GROUPS，重启生效。默认 full（与改动前一致）；
            过滤后为空会自动回退 full 并在此显示降级原因。
          </p>
        </div>
      )}

      <RefreshableContent refreshing={loading && packs.length > 0}>
        {loading && packs.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">加载中…</p>
        ) : error && packs.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-8 text-sm text-destructive">
            <p>{error}</p>
            <Button variant="outline" size="sm" className="cursor-pointer" onClick={() => void load()}>
              重试
            </Button>
          </div>
        ) : packs.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">
            暂无工具包描述符(注册层未产出任何工具包)
          </p>
        ) : (
          <div className="space-y-6">
            <section className="space-y-3">
              <h3 className="text-sm font-medium text-muted-foreground">核心装配({corePacks.length} 包·全会话注入)</h3>
              <div className="grid gap-3 lg:grid-cols-2">
                {corePacks.map((pack) => (
                  <ToolPackCard key={pack.name} pack={pack} />
                ))}
              </div>
            </section>
            <section className="space-y-3">
              <h3 className="text-sm font-medium text-muted-foreground">按需注入({optionalPacks.length} 包·条件注册)</h3>
              <div className="grid gap-3 lg:grid-cols-2">
                {optionalPacks.map((pack) => (
                  <ToolPackCard key={pack.name} pack={pack} />
                ))}
              </div>
            </section>
          </div>
        )}
      </RefreshableContent>
    </div>
  )
}
