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

import { useMemo, type ReactNode } from 'react'
import type { ToolEvent, ResearchInsight } from '@/lib/api/types'
import { getToolKind, getFriendlyToolLabel, getArg, getToolContent } from '@/components/chat/tool-use/utils'
import type { ToolKind } from '@/components/chat/tool-use/utils'
import {
  extractResearchSummary,
  extractInsights,
  formatScore,
  scoreBadgeClass,
  extractStringList,
} from '@/components/chat/tool-use/deep-research-utils'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Button } from '@/components/ui/button'
import {
  Monitor,
  Play,
  Terminal,
  Globe,
  Search,
  FileSearch,
  Wrench,
  Bot,
  Sparkles,
  Microscope,
  ExternalLink,
  Expand,
  X,
} from 'lucide-react'
import { EmbeddedVNC } from '@/components/vnc/embedded-vnc'
import { useAppSettings } from '@/providers/app-settings-provider'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

export type ToolPreviewPanelProps = Readonly<{
  tool: ToolEvent
  onClose: () => void
  onJumpToLatest?: () => void
  onOpenVNC?: () => void
  /** 会话 ID,用于构造 VNC WS URL (实时模式时内嵌 VNC) */
  sessionId?: string
  /** 实时模式标志: true=会话运行中(显示VNC), false=回放模式(显示截图) */
  isLive?: boolean
  /** 预览来源: 'auto'=自动追踪(会话运行中跟随最新工具), 'user'=用户手动点击历史工具
   * VNC粘性模式: auto时VNC持续显示(不随工具状态切换断开), user时显示截图 */
  previewSource?: 'auto' | 'user'
}>

type ConsoleRecord = { ps1: string; command: string; output: string }

type SearchResultItem = { url: string; title: string; snippet: string }

/* ------------------------------------------------------------------ */
/*  Content extractors                                                 */
/* ------------------------------------------------------------------ */

function getToolDescription(kind: ToolKind, t: (key: MessageKey) => string): string {
  const map: Record<ToolKind, MessageKey> = {
    bash: 'preview.tool.kind.bash',
    browser: 'preview.tool.kind.browser',
    search: 'preview.tool.kind.search',
    file: 'preview.tool.kind.file',
    mcp: 'preview.tool.kind.mcp',
    a2a: 'preview.tool.kind.a2a',
    knowledge: 'preview.tool.kind.knowledge',
    message: 'preview.tool.kind.message',
    deep_research: 'preview.tool.kind.deepResearch',
    default: 'preview.tool.kind.default',
  }
  return t(map[kind])
}

/* ------------------------------------------------------------------ */
/*  Jump-to-latest overlay button                                      */
/* ------------------------------------------------------------------ */

function JumpToLatestButton({ onClick }: { onClick: () => void }) {
  const { t } = useI18n()
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-card/90 backdrop-blur text-sm text-foreground hover:bg-card shadow-md border border-border transition-colors cursor-pointer"
    >
      <Play size={12} className="fill-current" />
      <span>{t('preview.jumpToLatest')}</span>
    </button>
  )
}

/* ------------------------------------------------------------------ */
/*  Sub-previews                                                       */
/* ------------------------------------------------------------------ */

function ShellPreview({ tool }: { tool: ToolEvent }) {
  const { t } = useI18n()
  const content = getToolContent(tool)
  const consoleData = content?.console
  const sessionId = getArg(tool.args, 'session_id')

  const records: ConsoleRecord[] = useMemo(() => {
    if (Array.isArray(consoleData)) return consoleData as ConsoleRecord[]
    return []
  }, [consoleData])

  return (
    <div className="flex flex-col gap-3 p-4 h-full">
      <div className="flex-1 rounded-lg overflow-hidden border border-neutral-700 bg-[#1e1e1e] flex flex-col min-h-0">
        <div className="text-center text-xs text-neutral-400 py-1.5 bg-[#2d2d2d] border-b border-neutral-700 flex-shrink-0">
          {sessionId || 'shell'}
        </div>
        {/* 外层flex容器约束高度(min-h-0防内容撑开),ScrollArea以h-full可靠滚动 */}
        <div className="flex-1 min-h-0 overflow-hidden">
          <ScrollArea className="h-full">
            <div className="p-4 font-mono text-sm leading-relaxed">
              {records.length > 0 ? records.map((rec, i) => {
                return (
                  <div key={i} className="mb-2">
                    <div>
                      <span className="text-success-400">{rec.ps1}</span>
                      {' '}
                      <span className="text-white">{rec.command}</span>
                    </div>
                    {rec.output && (
                      <pre className="text-neutral-300 whitespace-pre-wrap break-words mt-0.5">
                        {rec.output}
                      </pre>
                    )}
                  </div>
                )
              }) : (
                <span className="text-neutral-500">{t('preview.shell.waiting')}</span>
              )}
            </div>
          </ScrollArea>
        </div>
      </div>
    </div>
  )
}

function BrowserPreview({
  tool,
  onOpenVNC,
  sessionId,
  isLive,
  previewSource = 'auto',
}: {
  tool: ToolEvent
  onOpenVNC?: () => void
  sessionId?: string
  isLive?: boolean
  previewSource?: 'auto' | 'user'
}) {
  const { t } = useI18n()
  const content = getToolContent(tool)
  const screenshot = typeof content?.screenshot === 'string' ? content.screenshot : null
  // 操作结果摘要: 后端在 screenshot=null 时填充(CALLED=操作结果, CALLING=执行中提示)
  const message = typeof content?.message === 'string' ? content.message : null
  const url = getArg(tool.args, 'url', 'href', 'link')
  const isCalling = tool.status === 'calling'

  // VNC粘性模式: 自动追踪(previewSource='auto')时会话运行中持续显示VNC,
  // 不随工具状态切换(CALLING→CALLED)断开,消除闪烁;
  // 用户手动点击历史工具(previewSource='user')时仅工具执行中显示VNC,
  // 工具完成后显示截图,便于回看历史操作结果
  const showVNC = isLive && (previewSource === 'auto' || isCalling) && !!sessionId

  return (
    <div className="flex flex-col gap-3 p-4 h-full">
      {url && (
        <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-muted border text-sm text-muted-foreground flex-shrink-0">
          <Globe size={14} className="text-muted-foreground flex-shrink-0" />
          <span className="truncate">{url}</span>
        </div>
      )}
      <div className="flex-1 rounded-lg overflow-hidden border min-h-0 relative bg-black">
        {showVNC ? (
          // 实时模式: 内嵌 VNC 远程桌面 (viewOnly, 仅监控)
          <EmbeddedVNC sessionId={sessionId!} />
        ) : screenshot ? (
          // 回放模式: 显示截图
          <ScrollArea className="h-full">
            {/* eslint-disable-next-line @next/next/no-img-element -- 回放截图为运行时数据, 无法走 next/image 静态优化 */}
            <img
              src={screenshot}
              alt={t('preview.browser.screenshotAlt')}
              className="w-full h-auto"
            />
          </ScrollArea>
        ) : (
          // 兜底: 无截图且非实时 (工具调用中但VNC未就绪,或等待截图)
          <div className="flex flex-col items-center justify-center gap-2 h-full text-sm text-muted-foreground bg-card">
            {isCalling && <Monitor size={20} className="text-muted-foreground animate-pulse" />}
            <span>{message || (isCalling ? t('preview.browser.running') : t('preview.browser.waitingScreenshot'))}</span>
          </div>
        )}
        {/* 全屏展开按钮: 仅 VNC 模式下显示 */}
        {showVNC && onOpenVNC && (
          <button
            type="button"
            onClick={onOpenVNC}
            className="absolute bottom-3 right-3 w-9 h-9 rounded-full bg-neutral-800/80 text-white flex items-center justify-center shadow-lg hover:bg-neutral-700 transition-colors cursor-pointer z-10"
            aria-label={t('preview.browser.fullscreen')}
          >
            <Expand size={16} />
          </button>
        )}
      </div>
    </div>
  )
}

function SearchPreview({ tool }: { tool: ToolEvent }) {
  const { t } = useI18n()
  const content = getToolContent(tool)
  const rawResults = content?.results

  const results: SearchResultItem[] = useMemo(() => {
    if (Array.isArray(rawResults)) return rawResults as SearchResultItem[]
    return []
  }, [rawResults])

  const query = getArg(tool.args, 'query', 'q')

  return (
    <ScrollArea className="h-full">
      <div className="flex flex-col gap-1 p-4">
        {query && (
          <div className="text-sm text-muted-foreground mb-3">
            {t('preview.search.summary', { query, count: results.length })}
          </div>
        )}
        {results.length > 0 ? results.map((item, i) => (
          <a
            key={i}
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
            className="block p-3 rounded-lg hover:bg-accent transition-colors group"
          >
            <div className="text-xs text-success-700 dark:text-success-400 truncate mb-0.5">{item.url}</div>
            <div className="text-sm font-medium text-info-700 dark:text-info-400 group-hover:underline mb-1 line-clamp-1">
              {item.title}
            </div>
            {item.snippet && (
              <div className="text-xs text-muted-foreground line-clamp-2">{item.snippet}</div>
            )}
          </a>
        )) : (
          <div className="text-sm text-muted-foreground text-center py-8">{t('preview.search.empty')}</div>
        )}
      </div>
    </ScrollArea>
  )
}

function FileToolPreview({ tool }: { tool: ToolEvent }) {
  const { t } = useI18n()
  const content = getToolContent(tool)
  const fileContent = typeof content?.content === 'string' ? content.content : null
  const filepath = getArg(tool.args, 'filepath', 'path', 'pathname')

  return (
    <div className="flex flex-col gap-3 p-4 h-full">
      <div className="flex-1 rounded-lg overflow-hidden border border-neutral-700 bg-[#1e1e1e] flex flex-col min-h-0">
        {filepath && (
          <div className="text-center text-xs text-neutral-400 py-1.5 bg-[#2d2d2d] border-b border-neutral-700 flex-shrink-0 truncate px-4">
            {filepath}
          </div>
        )}
        {/* 外层flex容器约束高度(min-h-0防内容撑开),ScrollArea以h-full可靠滚动 */}
        <div className="flex-1 min-h-0 overflow-hidden">
          <ScrollArea className="h-full">
            <pre className="p-4 font-mono text-sm text-neutral-300 whitespace-pre-wrap break-words leading-relaxed">
              {fileContent ?? t('preview.file.waiting')}
            </pre>
          </ScrollArea>
        </div>
      </div>
    </div>
  )
}

function MCPPreview({ tool }: { tool: ToolEvent }) {
  const { t } = useI18n()
  const content = getToolContent(tool)
  const result = content?.result
  // MCP多模态: 后端剥离images base64后填充的图片URL列表
  const rawImages = content?.images
  const images: string[] = Array.isArray(rawImages)
    ? rawImages.filter((u): u is string => typeof u === 'string' && u.length > 0)
    : []

  return (
    <ScrollArea className="h-full">
      <div className="flex flex-col gap-4 p-4">
        <div className="flex flex-col gap-1">
          <div className="text-xs text-muted-foreground uppercase tracking-wide">{t('preview.mcp.info')}</div>
          <div className="rounded-lg border bg-muted p-3 text-sm">
            <div><span className="text-muted-foreground">{t('preview.tool.name')}</span><span className="text-foreground">{tool.name}</span></div>
            <div><span className="text-muted-foreground">{t('preview.tool.function')}</span><span className="text-foreground">{tool.function}</span></div>
            {Object.keys(tool.args).length > 0 && (
              <div className="mt-1">
                <span className="text-muted-foreground">{t('preview.tool.args')}</span>
                <pre className="text-xs text-foreground mt-1 whitespace-pre-wrap break-words">
                  {JSON.stringify(tool.args, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
        <div className="flex flex-col gap-1">
          <div className="text-xs text-muted-foreground uppercase tracking-wide">{t('preview.tool.result')}</div>
          <div className="rounded-lg border border-neutral-700 bg-[#1e1e1e] p-4">
            <pre className="font-mono text-sm text-neutral-300 whitespace-pre-wrap break-words">
              {result != null
                ? (typeof result === 'string' ? result : JSON.stringify(result, null, 2))
                : t('preview.tool.waitingResult')}
            </pre>
          </div>
        </div>
        {images.length > 0 && (
          <div className="flex flex-col gap-2">
            <div className="text-xs text-muted-foreground uppercase tracking-wide">{t('preview.mcp.images', { count: images.length })}</div>
            <div className="grid grid-cols-1 gap-2">
              {images.map((src, i) => (
                <a key={i} href={src} target="_blank" rel="noopener noreferrer" className="block rounded-lg overflow-hidden border hover:opacity-90 transition-opacity">
                  {/* eslint-disable-next-line @next/next/no-img-element -- MCP 返回图片为运行时地址, 无法走 next/image 静态优化 */}
                  <img src={src} alt={t('preview.mcp.imageAlt', { index: i + 1 })} className="w-full h-auto" />
                </a>
              ))}
            </div>
          </div>
        )}
      </div>
    </ScrollArea>
  )
}

function A2APreview({ tool }: { tool: ToolEvent }) {
  const { t } = useI18n()
  const content = getToolContent(tool)
  const result = content?.a2a_result

  const query = getArg(tool.args, 'query', 'message', 'input')

  return (
    <ScrollArea className="h-full">
      <div className="flex flex-col gap-4 p-4">
        <div className="flex flex-col gap-1">
          <div className="text-xs text-muted-foreground uppercase tracking-wide">{t('preview.a2a.info')}</div>
          <div className="rounded-lg border bg-muted p-3 text-sm">
            <div><span className="text-muted-foreground">{t('preview.a2a.tool')}</span><span className="text-foreground">{tool.name}</span></div>
            <div><span className="text-muted-foreground">{t('preview.tool.function')}</span><span className="text-foreground">{tool.function}</span></div>
            {query && <div><span className="text-muted-foreground">{t('preview.a2a.instruction')}</span><span className="text-foreground">{query}</span></div>}
          </div>
        </div>
        <div className="flex flex-col gap-1">
          <div className="text-xs text-muted-foreground uppercase tracking-wide">{t('preview.tool.result')}</div>
          <div className="rounded-lg border border-neutral-700 bg-[#1e1e1e] p-4">
            <pre className="font-mono text-sm text-neutral-300 whitespace-pre-wrap break-words">
              {result != null
                ? (typeof result === 'string' ? result : JSON.stringify(result, null, 2))
                : t('preview.tool.waitingResult')}
            </pre>
          </div>
        </div>
      </div>
    </ScrollArea>
  )
}

function DefaultPreview({ tool }: { tool: ToolEvent }) {
  const { t } = useI18n()
  return (
    <ScrollArea className="h-full">
      <div className="flex flex-col gap-4 p-4">
        <div className="rounded-lg border bg-muted p-3 text-sm">
          <div><span className="text-muted-foreground">{t('preview.tool.name')}</span><span className="text-foreground">{tool.name}</span></div>
          <div><span className="text-muted-foreground">{t('preview.tool.function')}</span><span className="text-foreground">{tool.function}</span></div>
        </div>
        {tool.content != null && (
          <div className="rounded-lg border border-neutral-700 bg-[#1e1e1e] p-4">
            <pre className="font-mono text-sm text-neutral-300 whitespace-pre-wrap break-words">
              {typeof tool.content === 'string' ? tool.content : JSON.stringify(tool.content, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </ScrollArea>
  )
}

/* ------------------------------------------------------------------ */
/*  Deep Research Preview                                               */
/* ------------------------------------------------------------------ */

/** 单条洞察展示 */
function InsightItem({ insight }: { insight: ResearchInsight }) {
  const { t } = useI18n()
  const score = typeof insight.relevance_score === 'number' ? insight.relevance_score : 0
  const title = insight.source_title || insight.source_url || t('preview.research.unknownSource')
  const url = insight.source_url
  return (
    <div className="rounded-lg border border-border bg-card p-3 hover:border-ring transition-colors">
      <div className="text-sm text-foreground leading-relaxed whitespace-pre-wrap break-words">
        {insight.content}
      </div>
      <div className="flex items-center justify-between gap-2 mt-2">
        <div className="flex items-center gap-1.5 min-w-0 flex-1">
          {url ? (
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-xs text-info-600 dark:text-info-400 hover:text-info-700 dark:hover:text-info-300 hover:underline truncate"
            >
              <ExternalLink size={11} className="flex-shrink-0" />
              <span className="truncate">{title}</span>
            </a>
          ) : (
            <span className="text-xs text-muted-foreground truncate">{title}</span>
          )}
        </div>
        <span
          className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs border flex-shrink-0 ${scoreBadgeClass(score)}`}
        >
          {formatScore(insight.relevance_score)}
        </span>
      </div>
    </div>
  )
}

/** 单个分档区域：标题 + 洞察列表 */
function FindingsSection({
  title,
  icon,
  insights,
  accentClass,
}: {
  title: string
  icon: ReactNode
  insights: ResearchInsight[]
  accentClass: string
}) {
  const { t } = useI18n()
  if (insights.length === 0) return null
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2">
        <span className={`inline-flex items-center justify-center w-6 h-6 rounded-md ${accentClass}`}>
          {icon}
        </span>
        <span className="text-sm font-medium text-foreground">{title}</span>
        <span className="text-xs text-muted-foreground">
          {t('preview.research.count', { count: insights.length })}
        </span>
      </div>
      <div className="flex flex-col gap-2">
        {insights.map((insight, i) => (
          <InsightItem key={i} insight={insight} />
        ))}
      </div>
    </div>
  )
}

function DeepResearchPreview({ tool }: { tool: ToolEvent }) {
  const { t } = useI18n()
  const summary = useMemo(() => extractResearchSummary(tool), [tool])

  // 异常数据兜底：从工具参数中提取 query 作为最小信息
  const queryFromArgs = getArg(tool.args, 'query', 'q')
  const displayQuery = summary?.query ?? queryFromArgs ?? t('preview.research.title')

  if (!summary) {
    return (
      <div className="flex items-center justify-center h-full p-4">
        <div className="text-sm text-muted-foreground">{t('preview.research.waiting')}</div>
      </div>
    )
  }

  const keyFindings = extractInsights(summary.key_findings)
  const additionalFindings = extractInsights(summary.additional_findings)
  const supplementary = extractInsights(summary.supplementary)
  const followUps = extractStringList(summary.follow_up_queries)
  const totalInsights = keyFindings.length + additionalFindings.length + supplementary.length
  const totalSources = typeof summary.total_sources === 'number' ? summary.total_sources : 0

  return (
    <ScrollArea className="h-full">
      <div className="flex flex-col gap-4 p-4">
        {/* 顶部信息卡：研究主题 + 统计数据 */}
        <div className="rounded-lg border bg-muted p-3">
          <div className="text-xs text-muted-foreground uppercase tracking-wide mb-1">
            {t('preview.research.topic')}
          </div>
          <div className="text-sm font-medium text-foreground break-words">{displayQuery}</div>
          <div className="flex items-center gap-4 mt-2 text-xs text-muted-foreground">
            <span>{t('preview.research.sources', { count: totalSources })}</span>
            <span>{t('preview.research.insights', { count: totalInsights })}</span>
          </div>
        </div>

        {/* 分档洞察展示 */}
        {totalInsights === 0 ? (
          <div className="text-sm text-muted-foreground text-center py-8">
            {t('preview.research.empty')}
          </div>
        ) : (
          <>
            <FindingsSection
              title={t('preview.research.keyFindings')}
              icon={<Sparkles size={12} className="text-success-700 dark:text-success-300" />}
              insights={keyFindings}
              accentClass="bg-success-100 dark:bg-success-950/40"
            />
            <FindingsSection
              title={t('preview.research.additionalFindings')}
              icon={<Sparkles size={12} className="text-warning-700 dark:text-warning-300" />}
              insights={additionalFindings}
              accentClass="bg-warning-100 dark:bg-warning-950/40"
            />
            <FindingsSection
              title={t('preview.research.supplementary')}
              icon={<Sparkles size={12} className="text-muted-foreground" />}
              insights={supplementary}
              accentClass="bg-muted"
            />
          </>
        )}

        {/* 未探索的后续查询 */}
        {followUps.length > 0 && (
          <div className="flex flex-col gap-2">
            <div className="text-xs text-muted-foreground uppercase tracking-wide">
              {t('preview.research.followUps')}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {followUps.map((q, i) => (
                <span
                  key={i}
                  className="inline-flex items-center px-2 py-1 rounded-md bg-muted text-xs text-muted-foreground border border-border"
                >
                  {q}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </ScrollArea>
  )
}

/* ------------------------------------------------------------------ */
/*  Main Component                                                     */
/* ------------------------------------------------------------------ */

/** 工具图标渲染器 - 用 switch 直接渲染，避免 render 中创建组件触发 ESLint 规则 */
function ToolIconRenderer({
  kind,
  size,
  className,
}: {
  kind: ToolKind
  size: number
  className?: string
}) {
  switch (kind) {
    case 'bash':
      return <Terminal size={size} className={className} />
    case 'browser':
      return <Globe size={size} className={className} />
    case 'search':
      return <Search size={size} className={className} />
    case 'deep_research':
      return <Microscope size={size} className={className} />
    case 'file':
      return <FileSearch size={size} className={className} />
    case 'mcp':
      return <Wrench size={size} className={className} />
    case 'a2a':
      return <Bot size={size} className={className} />
    case 'message':
      return <Monitor size={size} className={className} />
    default:
      return <Monitor size={size} className={className} />
  }
}

export function ToolPreviewPanel({
  tool,
  onClose,
  onJumpToLatest,
  onOpenVNC,
  sessionId,
  isLive,
  previewSource = 'auto',
}: ToolPreviewPanelProps) {
  const { t } = useI18n()
  const { app_name: appName } = useAppSettings()
  const kind = getToolKind(tool)
  const label = getFriendlyToolLabel(tool)
  const toolDesc = getToolDescription(kind, t)

  return (
    <div className="flex flex-col h-full rounded-xl bg-card shadow-xl overflow-hidden">
      {/* Header */}
      <div className="flex flex-col gap-2 px-4 py-3 border-b border-border bg-muted flex-shrink-0">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-foreground">
            {t('preview.header.machine', { app: appName })}
          </h2>
          <div className="flex items-center gap-1">
            {/* VNC全屏按钮: 会话运行时始终可用(不限于浏览器工具),便于用户随时查看远程桌面 */}
            {onOpenVNC && (
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={onOpenVNC}
                aria-label={t('preview.header.openVnc')}
                title={t('preview.header.openVnc')}
                className="cursor-pointer"
              >
                <Expand size={16} />
              </Button>
            )}
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onClose}
              aria-label={t('preview.header.closePreview')}
              className="cursor-pointer"
            >
              <X size={16} />
            </Button>
          </div>
        </div>
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Monitor size={14} className="text-muted-foreground flex-shrink-0" />
          <span>{t('preview.header.using', { app: appName })}</span>
          <span className="font-medium text-foreground">{toolDesc}</span>
        </div>
        <div className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 border border-border bg-muted text-foreground text-xs w-fit max-w-full">
          <ToolIconRenderer kind={kind} size={14} className="flex-shrink-0 text-muted-foreground" />
          <span className="truncate">{label}</span>
        </div>
      </div>

      {/* Content with overlaid jump button */}
      <div className="flex-1 overflow-hidden relative">
        {kind === 'bash' && <ShellPreview tool={tool} />}
        {kind === 'browser' && <BrowserPreview tool={tool} onOpenVNC={onOpenVNC} sessionId={sessionId} isLive={isLive} previewSource={previewSource} />}
        {kind === 'search' && <SearchPreview tool={tool} />}
        {kind === 'deep_research' && <DeepResearchPreview tool={tool} />}
        {kind === 'file' && <FileToolPreview tool={tool} />}
        {kind === 'mcp' && <MCPPreview tool={tool} />}
        {kind === 'a2a' && <A2APreview tool={tool} />}
        {(kind === 'default' || kind === 'message') && <DefaultPreview tool={tool} />}

        {/* "跳转实时" overlaid at bottom-center */}
        {onJumpToLatest && (
          <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-10">
            <JumpToLatestButton onClick={onJumpToLatest} />
          </div>
        )}
      </div>
    </div>
  )
}
