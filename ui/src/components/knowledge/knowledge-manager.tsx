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

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import {
  ArrowLeft,
  BookOpen,
  FileText,
  Files,
  LayoutGrid,
  Plus,
  Power,
  Pencil,
  Settings2,
  Trash,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { AssetNoPermission, AssetReadonlyHint } from '@/components/asset-permission-gate'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { useRefresh } from '@/hooks/use-refresh'
import { resolveClientLocale } from '@/i18n/client'
import { useI18n } from '@/i18n/provider'
import { translate } from '@/i18n/translate'
import { knowledgeApi } from '@/lib/api/knowledge'
import type {
  KnowledgeBase,
  KnowledgeDocument,
  ListKnowledgeBaseData,
} from '@/lib/api/types'
import { useMotion } from '@/providers/motion-provider'
import { KnowledgeSettingsForm } from './knowledge-form-dialog'
import { KnowledgeCreateWizard } from './knowledge-create-wizard'
import { DocumentImportPanel } from './document-import-dialog'
import { DocumentDetailView } from './document-detail-view'
import { toast } from 'sonner'

/** 格式化时间戳(本地时区短格式) */
function formatTime(value?: string | null): string {
  if (!value) return '-'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '-'
    : date.toLocaleString('zh-CN', { hour12: false })
}

/** 检索方式展示文案 */
function retrievalModeLabel(mode: string): string {
  const locale = resolveClientLocale()
  switch (mode) {
    case 'vector':
      return translate(locale, 'knowledge.common.retrieval.vector')
    case 'fulltext':
      return translate(locale, 'knowledge.common.retrieval.fulltext')
    case 'keyword':
      return translate(locale, 'knowledge.common.retrieval.keyword')
    default:
      return translate(locale, 'knowledge.common.retrieval.hybrid')
  }
}

/** 分段模式展示文案 */
function chunkModeLabel(kb: KnowledgeBase): string {
  const locale = resolveClientLocale()
  if (kb.chunk_mode === 'parent_child') {
    return translate(
      locale,
      kb.parent_child_mode === 'fulltext'
        ? 'knowledge.common.chunkMode.parentChildFulltext'
        : 'knowledge.common.chunkMode.parentChildParagraph',
    )
  }
  return translate(locale, 'knowledge.common.chunkMode.general')
}

/** 配置概览条目 */
function InfoItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 truncate text-sm" title={value}>
        {value}
      </dd>
    </div>
  )
}

/**
 * 知识库管理面板
 *
 * 左右布局:
 *  - 左侧: 知识库列表(切换选中/新建)
 *  - 右侧: 统一承载新建向导、知识库详情管理、设置编辑与文档详情, 全部内嵌展示
 *
 * 数据加载约定: effect体内零同步setState(React推荐模式),
 * 所有setState均位于promise回调或事件处理器中, 请求以序号ref做过期结果守卫。
 */
export function KnowledgeManager() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { canRead, canWrite } = useAssetPermission(
    'asset.library.knowledge.read',
    'asset.library.knowledge.write',
  )
  const [kbs, setKbs] = useState<KnowledgeBase[]>([])
  const [loading, setLoading] = useState(true)
  const [activeKbId, setActiveKbId] = useState<string | null>(null)

  const [documents, setDocuments] = useState<KnowledgeDocument[]>([])
  const [docsKbId, setDocsKbId] = useState<string | null>(null) // 已加载文档归属的库id

  // 右侧面板模式: 新建向导 / 设置编辑 / 文档详情 / 知识库管理
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState<KnowledgeBase | null>(null)
  const [importOpen, setImportOpen] = useState(false)
  const [kbDeleteTarget, setKbDeleteTarget] = useState<KnowledgeBase | null>(null)
  const [docDeleteTarget, setDocDeleteTarget] = useState<KnowledgeDocument | null>(null)
  const [deleting, setDeleting] = useState(false)
  // 文档详情视图目标(null=停留在文档列表)
  const [detailDoc, setDetailDoc] = useState<KnowledgeDocument | null>(null)

  // 请求过期守卫: 并发加载时仅最新请求的结果生效
  const kbLoadSeqRef = useRef(0)
  const docsLoadSeqRef = useRef(0)

  const activeKb = kbs.find((kb) => kb.kb_id === activeKbId) ?? null
  const docsLoading = activeKbId !== null && docsKbId !== activeKbId
  const visibleDocs = docsKbId === activeKbId ? documents : []
  const docCharCount = visibleDocs.reduce((sum, doc) => sum + doc.char_count, 0)
  const docChunkCount = visibleDocs.reduce((sum, doc) => sum + doc.chunk_count, 0)

  // 切换知识库时在渲染期重置右侧的子视图(React推荐模式, 避免effect级联渲染)
  const [prevActiveKbId, setPrevActiveKbId] = useState(activeKbId)
  if (prevActiveKbId !== activeKbId) {
    setPrevActiveKbId(activeKbId)
    setEditing(null)
    setImportOpen(false)
    setDetailDoc(null)
  }

  /** 应用知识库列表(保持选中项, 失效时回到总览; 初始加载与刷新共用) */
  const applyKnowledgeBaseList = useCallback((data: ListKnowledgeBaseData) => {
    setKbs(data.knowledge_bases)
    setActiveKbId((current) => {
      if (current && data.knowledge_bases.some((kb) => kb.kb_id === current)) {
        return current
      }
      return null
    })
  }, [])

  /** 刷新知识库列表(事件处理器路径: 变更后重载) */
  const loadKnowledgeBases = useCallback(async () => {
    setLoading(true)
    const seq = ++kbLoadSeqRef.current
    try {
      const data = await knowledgeApi.listKnowledgeBases()
      if (seq !== kbLoadSeqRef.current) return // 已有更新请求, 丢弃过期结果
      applyKnowledgeBaseList(data)
    } catch (error) {
      if (seq === kbLoadSeqRef.current) {
        toast.error(t('knowledge.list.loadFailed'), {
          description:
            error instanceof Error ? error.message : t('knowledge.common.errorHint'),
        })
      }
    } finally {
      if (seq === kbLoadSeqRef.current) {
        setLoading(false)
      }
    }
  }, [applyKnowledgeBaseList, t])

  /** 手动刷新: 数据加载与成功提示分离, 最短展示时长由 useRefresh 按动效开关决定 */
  const refreshKnowledgeBases = useCallback(async () => {
    await loadKnowledgeBases()
    toast.success(t('knowledge.common.refreshed'))
  }, [loadKnowledgeBases, t])

  const { refreshing, refresh } = useRefresh(refreshKnowledgeBases)

  /** 加载选中库的文档列表(结果带归属库id, 供渲染期派生loading) */
  useEffect(() => {
    if (!canRead) return
    if (!activeKbId) return
    const kbId = activeKbId
    const seq = ++docsLoadSeqRef.current
    knowledgeApi
      .listDocuments(kbId)
      .then((data) => {
        if (seq !== docsLoadSeqRef.current) return
        setDocuments(data.documents)
        setDocsKbId(kbId)
      })
      .catch((error) => {
        if (seq === docsLoadSeqRef.current) {
          toast.error(t('knowledge.list.docsLoadFailed'), {
            description:
              error instanceof Error ? error.message : t('knowledge.common.errorHint'),
          })
        }
      })
    return () => {
      docsLoadSeqRef.current += 1 // 卸载/切换库时使未完成请求失效
    }
  }, [canRead, activeKbId])

  // 初始加载(kb列表; 文档列表由activeKbId effect驱动)
  useEffect(() => {
    if (!canRead) return
    let cancelled = false
    knowledgeApi
      .listKnowledgeBases()
      .then((data) => {
        if (!cancelled) applyKnowledgeBaseList(data)
      })
      .catch((error) => {
        if (!cancelled) {
          toast.error(t('knowledge.list.loadFailed'), {
            description:
              error instanceof Error ? error.message : t('knowledge.common.errorHint'),
          })
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [canRead, applyKnowledgeBaseList])

  /** 刷新选中库的文档列表(导入/删除后复用, 事件路径setState合法) */
  const refreshDocuments = useCallback(async (kbId: string) => {
    // 过期守卫: 与effect共用序号源,刷新期间切库/重挂载后到达的旧响应直接丢弃,
    // 防止setDocsKbId(旧库)覆盖新库状态导致视图卡在"加载中"
    const seq = ++docsLoadSeqRef.current
    try {
      const data = await knowledgeApi.listDocuments(kbId)
      if (seq !== docsLoadSeqRef.current) return
      setDocuments(data.documents)
      setDocsKbId(kbId)
    } catch (error) {
      if (seq !== docsLoadSeqRef.current) return
      toast.error(t('knowledge.list.docsLoadFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
    }
  }, [t])

  /** 切换到某个知识库(退出新建/编辑/导入/详情子视图) */
  const selectKnowledgeBase = (kbId: string) => {
    setCreating(false)
    setEditing(null)
    setImportOpen(false)
    setDetailDoc(null)
    setActiveKbId(kbId)
  }

  /** 编辑知识库提交(含检索配置和分块参数) */
  const handleFormSubmit = async (data: {
    name: string;
    description: string;
    icon: string;
    retrieval_mode: string;
    embedding_base_url: string;
    embedding_model: string;
    embedding_dim: number;
    similarity_threshold: number;
    chunk_size: number;
    chunk_overlap: number;
  }): Promise<boolean> => {
    if (!canWrite || !editing) return false
    try {
      await knowledgeApi.updateKnowledgeBase(editing.kb_id, data)
      toast.success(t('knowledge.list.updateSuccess'))
      setEditing(null)
      await loadKnowledgeBases()
      return true
    } catch (error) {
      toast.error(t('knowledge.list.updateFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
      return false
    }
  }

  /** 删除知识库(级联删除文档与索引) */
  const handleKbDelete = async () => {
    if (!canWrite || !kbDeleteTarget || deleting) return
    setDeleting(true)
    try {
      await knowledgeApi.deleteKnowledgeBase(kbDeleteTarget.kb_id)
      toast.success(t('knowledge.list.deleteSuccess'))
      setKbDeleteTarget(null)
      await loadKnowledgeBases()
    } catch (error) {
      toast.error(t('knowledge.list.deleteFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
    } finally {
      setDeleting(false)
    }
  }

  /** 切换知识库启停(进行中守卫防连击竞态) */
  const [togglingKbId, setTogglingKbId] = useState<string | null>(null)
  const handleToggleEnabled = async (kb: KnowledgeBase) => {
    if (!canWrite || togglingKbId) return
    setTogglingKbId(kb.kb_id)
    try {
      await knowledgeApi.updateKnowledgeBase(kb.kb_id, { enabled: !kb.enabled })
      await loadKnowledgeBases()
    } catch (error) {
      toast.error(t('knowledge.list.toggleFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
    } finally {
      setTogglingKbId(null)
    }
  }

  /** 导入文档(文本直读或base64二进制通道, encoding透传服务端) */
  const handleImport = async (filename: string, content: string, encoding: 'text' | 'base64') => {
    if (!canWrite || !activeKbId) return false
    try {
      const created = await knowledgeApi.importDocument(activeKbId, {
        filename,
        content,
        encoding,
      })
      toast.success(t('knowledge.list.importSuccess', { count: created.chunk_count }))
      await refreshDocuments(activeKbId)
      return true
    } catch (error) {
      toast.error(t('knowledge.list.importFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
      return false
    }
  }

  /** 删除文档 */
  const handleDocDelete = async () => {
    if (!canWrite || !activeKbId || !docDeleteTarget || deleting) return
    setDeleting(true)
    try {
      await knowledgeApi.deleteDocument(activeKbId, docDeleteTarget.doc_id)
      toast.success(t('knowledge.list.docDeleteSuccess'))
      setDocDeleteTarget(null)
      await refreshDocuments(activeKbId)
    } catch (error) {
      toast.error(t('knowledge.list.docDeleteFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
    } finally {
      setDeleting(false)
    }
  }

  if (!canRead) {
    return <AssetNoPermission />
  }

  return (
    <div className="flex h-full min-h-0 flex-col md:flex-row">
      {/* 左侧: 知识库列表(移动端置顶, 桌面端固定侧栏) */}
      <div className="flex max-h-[45%] w-full shrink-0 flex-col border-b bg-card md:max-h-none md:w-72 md:border-b-0 md:border-r">
        <div className="flex items-center justify-between border-b px-4 py-4">
          <h2 className="flex min-h-7 items-center gap-2 text-xl font-semibold">
            {/* 侧边栏展开/收起按钮: 左上角常驻 */}
            <SidebarTrigger className={HEADER_SIDEBAR_TRIGGER_CLASS} />
            {t('knowledge.common.knowledgeBase')}
          </h2>
          <div className="flex items-center gap-1">
            <Button
              size="icon-xs"
              variant="ghost"
              className="cursor-pointer"
              title={refreshing ? t('knowledge.common.refreshing') : t('knowledge.common.refresh')}
              disabled={loading || refreshing}
              onClick={() => void refresh()}
            >
              <RefreshIcon spinning={refreshing} />
            </Button>
            {canWrite && (
              <Button
                size="icon-xs"
                className="cursor-pointer"
                title={t('knowledge.common.newKnowledgeBase')}
                onClick={() => {
                  setEditing(null)
                  setCreating(true)
                }}
              >
                <Plus />
              </Button>
            )}
          </div>
        </div>
        <RefreshableContent
          refreshing={refreshing && kbs.length > 0}
          className="min-h-0 flex-1"
          contentClassName="h-full overflow-y-auto p-2"
        >
          {loading && kbs.length === 0 && (
            <p className="px-2 py-4 text-sm text-muted-foreground">{t('common.loading')}</p>
          )}
          {!loading && kbs.length === 0 && (
            <p className="px-2 py-4 text-sm text-muted-foreground">
              {t('knowledge.list.empty')}
            </p>
          )}
          <button
            type="button"
            onClick={() => {
              setCreating(false)
              setEditing(null)
              setImportOpen(false)
              setDetailDoc(null)
              setActiveKbId(null)
            }}
            className={`mb-1 flex w-full cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-left text-sm ${
              !creating && !activeKbId ? 'bg-muted' : 'hover:bg-accent'
            }`}
          >
            <LayoutGrid className="h-4 w-4 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 truncate">{t('knowledge.common.allKnowledgeBases')}</span>
            <span className="shrink-0 text-xs text-muted-foreground">{kbs.length}</span>
          </button>
          {creating && (
            <div className="mb-1 flex w-full items-center gap-2 rounded-lg bg-muted px-3 py-2 text-left text-sm">
              <Plus className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0 flex-1 truncate">{t('knowledge.common.newKnowledgeBase')}</span>
            </div>
          )}
          {kbs.map((kb) => (
            <div
              key={kb.kb_id}
              role="button"
              tabIndex={0}
              onClick={() => selectKnowledgeBase(kb.kb_id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  selectKnowledgeBase(kb.kb_id)
                }
              }}
              className={`mb-1 flex w-full cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-left text-sm ${
                !creating && kb.kb_id === activeKbId ? 'bg-muted' : 'hover:bg-accent'
              }`}
            >
              {kb.icon ? (
                <span className="flex h-4 w-4 shrink-0 items-center justify-center text-base leading-none">
                  {kb.icon}
                </span>
              ) : (
                <BookOpen className="h-4 w-4 shrink-0 text-muted-foreground" />
              )}
              <span className="min-w-0 flex-1">
                <span className="block truncate">{kb.name}</span>
                {kb.description && (
                  <span className="block truncate text-xs text-muted-foreground">
                    {kb.description}
                  </span>
                )}
              </span>
              {!kb.enabled && (
                <Badge variant="secondary" className="shrink-0 text-xs">
                  {t('knowledge.common.disabled')}
                </Badge>
              )}
            </div>
          ))}
        </RefreshableContent>
      </div>

      {/* 右侧: 统一承载新建/管理/设置/文档详情 */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        {!canWrite && <AssetReadonlyHint className="mx-4 mt-3" />}
        {canWrite && creating ? (
          <KnowledgeCreateWizard
            onCancel={() => setCreating(false)}
            onCreated={async (kbId) => {
              setCreating(false)
              setActiveKbId(kbId)
              await loadKnowledgeBases()
              await refreshDocuments(kbId)
            }}
          />
        ) : canWrite && editing ? (
          <KnowledgeSettingsForm
            key={editing.kb_id}
            editing={editing}
            onSubmit={handleFormSubmit}
            onCancel={() => setEditing(null)}
          />
        ) : detailDoc && activeKb ? (
          <DocumentDetailView
            kbId={activeKb.kb_id}
            document={detailDoc}
            readOnly={!canWrite}
            onBack={() => setDetailDoc(null)}
            onChanged={() => void refreshDocuments(activeKb.kb_id)}
          />
        ) : !activeKb ? (
          kbs.length === 0 ? (
            <div className={`flex h-full flex-col items-center justify-center gap-3 px-6 text-center${motionEnabled ? ' motion-fade-up' : ''}`}>
              <BookOpen className="h-10 w-10 text-muted-foreground/40" />
              <div>
                <p className="text-sm font-medium">{t('knowledge.list.emptyTitle')}</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {t('knowledge.list.emptyDescription')}
                </p>
              </div>
              {canWrite && (
                <Button className="cursor-pointer" onClick={() => setCreating(true)}>
                  <Plus />
                  {t('knowledge.common.newKnowledgeBase')}
                </Button>
              )}
            </div>
          ) : (
            <div className="flex h-full min-h-0 flex-col">
              {/* 总览头部 */}
              <div className="shrink-0 border-b px-4 py-4 md:px-6">
                <div className="mx-auto w-full max-w-5xl">
                  <h1 className="text-lg font-semibold">{t('knowledge.common.allKnowledgeBases')}</h1>
                  <p className="mt-0.5 text-sm text-muted-foreground">
                    {t('knowledge.list.overviewSubtitle', { count: kbs.length })}
                  </p>
                </div>
              </div>
              {/* 知识库卡片: 仅展示图标/名称/配置, 点击进入详情 */}
              <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
                <div className="mx-auto grid w-full max-w-5xl grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {kbs.map((kb, index) => (
                    <button
                      key={kb.kb_id}
                      type="button"
                      onClick={() => selectKnowledgeBase(kb.kb_id)}
                      title={t('knowledge.list.cardTitle', { name: kb.name })}
                      className={`flex cursor-pointer flex-col gap-3 rounded-xl border bg-card p-4 text-left transition-colors hover:border-primary/40 hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50${motionEnabled ? ' motion-list-item' : ''}`}
                      style={
                        motionEnabled
                          ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                          : undefined
                      }
                    >
                      <div className="flex items-start gap-3">
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-lg text-primary">
                          {kb.icon || <BookOpen className="h-5 w-5" />}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="truncate text-sm font-medium">{kb.name}</span>
                            {!kb.enabled && (
                              <Badge variant="outline" className="shrink-0 text-[10px]">
                                {t('knowledge.common.disabled')}
                              </Badge>
                            )}
                          </div>
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        <Badge variant="outline" className="text-[10px]">
                          {chunkModeLabel(kb)}
                        </Badge>
                        <Badge variant="outline" className="text-[10px]">
                          {kb.index_method === 'economy'
                            ? t('knowledge.common.index.economy')
                            : t('knowledge.common.index.highQuality')}
                        </Badge>
                        <Badge variant="outline" className="text-[10px]">
                          {retrievalModeLabel(kb.retrieval_mode)}
                        </Badge>
                        <Badge variant="outline" className="text-[10px]">
                          {t('knowledge.common.chunkSizeBadge', { count: kb.chunk_size })}
                        </Badge>
                        <Badge variant="outline" className="text-[10px]">
                          Top K {kb.top_k}
                        </Badge>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )
        ) : (
          <>
            {/* 知识库信息 + 管理操作(固定头部) */}
            <div className="shrink-0 border-b px-4 py-4 md:px-6">
              <div className="mx-auto flex w-full max-w-4xl flex-wrap items-start justify-between gap-3">
                <div className="flex min-w-0 items-start gap-3">
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    className="mt-0.5 shrink-0 cursor-pointer"
                    title={t('knowledge.list.backToAll')}
                    onClick={() => setActiveKbId(null)}
                  >
                    <ArrowLeft />
                  </Button>
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-lg text-primary">
                    {activeKb.icon || <BookOpen className="h-5 w-5" />}
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h1 className="truncate text-lg font-semibold">{activeKb.name}</h1>
                      <Badge variant={activeKb.enabled ? 'secondary' : 'outline'} className="text-xs">
                        {activeKb.enabled
                          ? t('knowledge.common.enabled')
                          : t('knowledge.common.disabled')}
                      </Badge>
                    </div>
                    {activeKb.description && (
                      <p className="mt-0.5 text-sm text-muted-foreground">
                        {activeKb.description}
                      </p>
                    )}
                    <p className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                      <span>{chunkModeLabel(activeKb)}</span>
                      <span aria-hidden>·</span>
                      <span>
                        {activeKb.index_method === 'economy'
                          ? t('knowledge.common.index.economy')
                          : t('knowledge.common.index.highQuality')}
                      </span>
                      <span aria-hidden>·</span>
                      <span>{retrievalModeLabel(activeKb.retrieval_mode)}</span>
                    </p>
                  </div>
                </div>
                {canWrite && (
                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    className="cursor-pointer"
                    onClick={() => setEditing(activeKb)}
                  >
                    <Pencil />
                    {t('knowledge.list.editSettings')}
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="cursor-pointer"
                    disabled={togglingKbId === activeKb.kb_id}
                    onClick={() => void handleToggleEnabled(activeKb)}
                  >
                    <Power />
                    {togglingKbId === activeKb.kb_id
                      ? t('knowledge.common.processing')
                      : activeKb.enabled
                        ? t('knowledge.list.disable')
                        : t('knowledge.list.enable')}
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="cursor-pointer text-destructive hover:text-destructive"
                    onClick={() => setKbDeleteTarget(activeKb)}
                  >
                    <Trash />
                    {t('common.delete')}
                  </Button>
                </div>
                )}
              </div>
            </div>

            {/* 管理内容(内部滚动区) */}
            <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
              <div className="mx-auto flex w-full max-w-4xl flex-col gap-4">
                {/* 配置概览 */}
                <section className="overflow-hidden rounded-xl border bg-card">
                  <div className="flex items-center gap-2 border-b px-4 py-2.5 text-sm font-medium">
                    <Settings2 className="h-4 w-4 text-muted-foreground" />
                    {t('knowledge.list.configOverview')}
                  </div>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-3 p-4 sm:grid-cols-3 lg:grid-cols-4">
                    <InfoItem
                      label={t('knowledge.common.chunkModeLabel')}
                      value={chunkModeLabel(activeKb)}
                    />
                    <InfoItem
                      label={t('knowledge.list.label.chunkSize')}
                      value={t('knowledge.common.charCount', { count: activeKb.chunk_size })}
                    />
                    <InfoItem
                      label={t('knowledge.list.label.chunkOverlap')}
                      value={t('knowledge.common.charCount', { count: activeKb.chunk_overlap })}
                    />
                    <InfoItem
                      label={t('knowledge.common.indexMethod')}
                      value={
                        activeKb.index_method === 'economy'
                          ? t('knowledge.common.index.economy')
                          : t('knowledge.common.index.highQuality')
                      }
                    />
                    <InfoItem
                      label={t('knowledge.common.retrievalMode')}
                      value={retrievalModeLabel(activeKb.retrieval_mode)}
                    />
                    <InfoItem label="Top K" value={String(activeKb.top_k)} />
                    <InfoItem
                      label={t('knowledge.list.label.similarityThreshold')}
                      value={activeKb.similarity_threshold.toFixed(2)}
                    />
                    <InfoItem
                      label={t('knowledge.common.rerankModel')}
                      value={activeKb.rerank_model || t('knowledge.list.value.notEnabled')}
                    />
                    <InfoItem
                      label={t('knowledge.common.embeddingModel')}
                      value={activeKb.embedding_model || t('knowledge.list.value.globalDefault')}
                    />
                    <InfoItem
                      label={t('knowledge.common.ollamaBaseUrl')}
                      value={
                        activeKb.embedding_base_url || t('knowledge.list.value.globalDefault')
                      }
                    />
                    <InfoItem
                      label={t('knowledge.list.label.createdAt')}
                      value={formatTime(activeKb.created_at)}
                    />
                    <InfoItem
                      label={t('knowledge.list.label.updatedAt')}
                      value={formatTime(activeKb.updated_at)}
                    />
                  </dl>
                </section>

                {/* 文档管理 */}
                <section className="overflow-hidden rounded-xl border bg-card">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
                    <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
                      <Files className="h-4 w-4 text-muted-foreground" />
                      {t('knowledge.list.docs.title')}
                      <Badge variant="secondary" className="text-xs">
                        {visibleDocs.length}
                      </Badge>
                      <span className="text-xs font-normal text-muted-foreground">
                        {t('knowledge.common.docStats', {
                          chars: docCharCount.toLocaleString(),
                          chunks: docChunkCount.toLocaleString(),
                        })}
                      </span>
                    </div>
                    {canWrite && (
                      <Button
                        size="sm"
                        className="cursor-pointer"
                        disabled={!activeKb.enabled}
                        title={
                          activeKb.enabled
                            ? t('knowledge.common.importDocuments')
                            : t('knowledge.list.docs.importDisabled')
                        }
                        onClick={() => setImportOpen((open) => !open)}
                      >
                        <Plus />
                        {importOpen
                          ? t('knowledge.list.docs.collapseImport')
                          : t('knowledge.common.importDocuments')}
                      </Button>
                    )}
                  </div>

                  {/* 内嵌导入面板(非弹窗) */}
                  {canWrite && importOpen && (
                    <div className="border-b p-3">
                      <DocumentImportPanel
                        kbName={activeKb.name}
                        onSubmit={handleImport}
                        onClose={() => setImportOpen(false)}
                      />
                    </div>
                  )}

                  {docsLoading ? (
                    <p className="px-4 py-6 text-sm text-muted-foreground">
                      {t('common.loading')}
                    </p>
                  ) : visibleDocs.length === 0 ? (
                    <p className="px-4 py-6 text-sm text-muted-foreground">
                      {t('knowledge.list.docs.empty')}
                    </p>
                  ) : (
                    visibleDocs.map((doc) => (
                      <div
                        key={doc.doc_id}
                        className="flex items-center gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
                      >
                        <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                        <button
                          type="button"
                          className="min-w-0 flex-1 cursor-pointer truncate text-left hover:text-primary hover:underline"
                          title={t('knowledge.list.docs.viewDetail', { name: doc.filename })}
                          onClick={() => setDetailDoc(doc)}
                        >
                          {doc.filename}
                        </button>
                        <span className="shrink-0 text-xs text-muted-foreground">
                          {t('knowledge.common.docStats', {
                            chars: doc.char_count.toLocaleString(),
                            chunks: doc.chunk_count,
                          })}
                        </span>
                        <span className="hidden shrink-0 text-xs text-muted-foreground md:inline">
                          {formatTime(doc.created_at)}
                        </span>
                        {canWrite && (
                          <Button
                            size="icon-xs"
                            variant="ghost"
                            className="shrink-0 cursor-pointer text-muted-foreground hover:text-destructive"
                            title={t('knowledge.list.docs.delete')}
                            onClick={() => setDocDeleteTarget(doc)}
                          >
                            <Trash />
                          </Button>
                        )}
                      </div>
                    ))
                  )}
                </section>
              </div>
            </div>
          </>
        )}
      </div>

      {/* 知识库删除确认 */}
      {canWrite && (
        <>
          <ConfirmDialog
            open={!!kbDeleteTarget}
            onOpenChange={(open) => {
              if (!open) setKbDeleteTarget(null)
            }}
            title={t('knowledge.list.deleteKb.title')}
            description={t('knowledge.list.deleteKb.description', {
              name: kbDeleteTarget?.name ?? '',
            })}
            confirmText={t('common.confirmDelete')}
            loading={deleting}
            onConfirm={() => void handleKbDelete()}
          />

          {/* 文档删除确认 */}
          <ConfirmDialog
            open={!!docDeleteTarget}
            onOpenChange={(open) => {
              if (!open) setDocDeleteTarget(null)
            }}
            title={t('knowledge.list.deleteDoc.title')}
            description={t('knowledge.list.deleteDoc.description', {
              name: docDeleteTarget?.filename ?? '',
            })}
            confirmText={t('common.confirmDelete')}
            loading={deleting}
            onConfirm={() => void handleDocDelete()}
          />
        </>
      )}
    </div>
  )
}
