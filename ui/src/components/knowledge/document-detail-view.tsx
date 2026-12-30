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
import {
  ArrowLeft,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileText,
  Hash,
  Layers,
  Pencil,
  Plus,
  Trash,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { knowledgeApi } from '@/lib/api/knowledge'
import { useRefresh } from '@/hooks/use-refresh'
import { SidebarTrigger } from '@/components/ui/sidebar'
import { useI18n } from '@/i18n/provider'
import type {
  KnowledgeChunk,
  KnowledgeDocument,
  KnowledgeDocumentDetail,
} from '@/lib/api/types'
import { ChunkFormDialog } from './chunk-form-dialog'
import { ChunkVectorDialog } from './chunk-vector-dialog'
import { toast } from 'sonner'

/** 分块分页可选每页条数 */
const PAGE_SIZE_OPTIONS = [10, 20, 50, 100] as const
const DEFAULT_PAGE_SIZE = 10

/** 格式化时间戳(本地时区短格式) */
function formatTime(value?: string | null): string {
  if (!value) return '-'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '-'
    : date.toLocaleString('zh-CN', { hour12: false })
}

type DocumentDetailViewProps = Readonly<{
  /** 所属知识库id */
  kbId: string
  /** 文档列表条目(提供基本信息与id) */
  document: KnowledgeDocument
  /** 返回文档列表 */
  onBack: () => void
  /** 分块增删后通知父级刷新文档列表(分块计数变化) */
  onChanged?: () => void
  /** 只读模式(无知识库写码): 隐藏分块与向量的写入口 */
  readOnly?: boolean
}>

/**
 * 知识文档详情视图
 *
 * 展示文档原文, 并支持检索分块与检索向量的查看/新增/编辑/删除:
 *  - 分块: 增删改(内容变更后服务端按正文重算向量)
 *  - 向量: 查看词元视图 / 编辑(重建) / 删除(置空后不再被检索)
 *
 * 数据加载约定: 请求以序号ref做过期守卫, 避免并发刷新时旧结果覆盖新状态。
 */
export function DocumentDetailView({
  kbId,
  document,
  onBack,
  onChanged,
  readOnly = false,
}: DocumentDetailViewProps) {
  const { t } = useI18n()
  const [detail, setDetail] = useState<KnowledgeDocumentDetail | null>(null)
  const [chunks, setChunks] = useState<KnowledgeChunk[]>([]) // 当前页分块
  const [total, setTotal] = useState(0) // 分块总数(服务端)
  const [loadedDocKey, setLoadedDocKey] = useState('') // 已加载文档键(派生加载态)
  const [loadedPageKey, setLoadedPageKey] = useState('') // 已加载页码键(派生加载态)

  const [editingChunk, setEditingChunk] = useState<KnowledgeChunk | null>(null)
  const [chunkFormOpen, setChunkFormOpen] = useState(false)
  const [vectorTarget, setVectorTarget] = useState<KnowledgeChunk | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<KnowledgeChunk | null>(null)
  const [clearVectorTarget, setClearVectorTarget] = useState<KnowledgeChunk | null>(null)
  const [busy, setBusy] = useState(false)

  // 分块分页(服务端分页: 翻页/改每页条数触发查询)
  const [pageSize, setPageSize] = useState<number>(DEFAULT_PAGE_SIZE)
  const [page, setPage] = useState(1)
  // 变更后自增以触发重新加载(详情+当前页分块)
  const [reloadKey, setReloadKey] = useState(0)

  const detailSeqRef = useRef(0)
  const chunksSeqRef = useRef(0)

  // 加载态由"已加载键 vs 视图键"派生(视图键不含reloadKey): 刷新/变更时不闪加载态
  const docViewKey = `${kbId}:${document.doc_id}`
  const pageViewKey = `${page}:${pageSize}`
  const detailLoading = loadedDocKey !== docViewKey
  const chunksLoading = loadedPageKey !== pageViewKey
  const totalPages = Math.max(1, Math.ceil(total / pageSize))

  /** 触发详情与当前页分块重新加载(变更后调用) */
  const refresh = useCallback(() => setReloadKey((key) => key + 1), [])

  /** 并行拉取详情与当前页分块(手动刷新与动效反馈解耦) */
  const reloadDetail = useCallback(async () => {
    const detailSeq = ++detailSeqRef.current
    const chunksSeq = ++chunksSeqRef.current
    const detailKey = `${kbId}:${document.doc_id}`
    const pageKey = `${page}:${pageSize}`
    try {
      const [detailData, chunksData] = await Promise.all([
        knowledgeApi.getDocument(kbId, document.doc_id),
        knowledgeApi.listChunks(kbId, document.doc_id, {
          offset: (page - 1) * pageSize,
          limit: pageSize,
        }),
      ])
      if (detailSeq === detailSeqRef.current) {
        setDetail(detailData)
        setLoadedDocKey(detailKey)
      }
      if (chunksSeq === chunksSeqRef.current) {
        // 删除后当前页可能越界(空页): 回退一页由 effect 重取
        if (chunksData.chunks.length === 0 && chunksData.total > 0 && page > 1) {
          setPage(page - 1)
        } else {
          setChunks(chunksData.chunks)
          setTotal(chunksData.total)
          setLoadedPageKey(pageKey)
        }
      }
      toast.success(t('knowledge.common.refreshed'))
    } catch (error) {
      toast.error(t('knowledge.detail.refreshFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
    }
  }, [kbId, document.doc_id, page, pageSize, t])

  const { refreshing, refresh: handleManualRefresh } = useRefresh(reloadDetail)

  // 文档详情(切换文档/刷新时加载; setState仅位于promise回调中, effect体零同步setState)
  useEffect(() => {
    const seq = ++detailSeqRef.current
    const key = `${kbId}:${document.doc_id}`
    knowledgeApi
      .getDocument(kbId, document.doc_id)
      .then((data) => {
        if (seq !== detailSeqRef.current) return
        setDetail(data)
        setLoadedDocKey(key)
      })
      .catch((error) => {
        if (seq !== detailSeqRef.current) return
        setLoadedDocKey(key)
        toast.error(t('knowledge.detail.loadDetailFailed'), {
          description:
            error instanceof Error ? error.message : t('knowledge.common.errorHint'),
        })
      })
    return () => {
      detailSeqRef.current += 1 // 卸载/切换文档时使未完成请求失效
    }
  }, [kbId, document.doc_id, reloadKey, t])

  // 当前页分块(翻页/改每页条数/刷新时加载)
  useEffect(() => {
    const seq = ++chunksSeqRef.current
    const key = `${page}:${pageSize}`
    knowledgeApi
      .listChunks(kbId, document.doc_id, {
        offset: (page - 1) * pageSize,
        limit: pageSize,
      })
      .then((data) => {
        if (seq !== chunksSeqRef.current) return
        // 删除后当前页可能越界(空页): 回退一页重取(不落地空态, 交由下一页请求)
        if (data.chunks.length === 0 && data.total > 0 && page > 1) {
          setPage(page - 1)
          return
        }
        setChunks(data.chunks)
        setTotal(data.total)
        setLoadedPageKey(key)
      })
      .catch((error) => {
        if (seq !== chunksSeqRef.current) return
        setLoadedPageKey(key)
        toast.error(t('knowledge.detail.loadChunksFailed'), {
          description:
            error instanceof Error ? error.message : t('knowledge.common.errorHint'),
        })
      })
    return () => {
      chunksSeqRef.current += 1 // 卸载/翻页时使未完成请求失效
    }
  }, [kbId, document.doc_id, page, pageSize, reloadKey, t])

  /** 新增/编辑分块内容提交 */
  const handleChunkSubmit = async (content: string): Promise<boolean> => {
    try {
      if (editingChunk) {
        await knowledgeApi.updateChunk(kbId, editingChunk.chunk_id, { content })
        toast.success(t('knowledge.detail.chunkUpdated'))
      } else {
        await knowledgeApi.createChunk(kbId, document.doc_id, { content })
        // 新增分块追加在末尾: 跳到末页以便直接看到新块
        setPage(Math.max(1, Math.ceil((total + 1) / pageSize)))
        toast.success(t('knowledge.detail.chunkCreated'))
      }
      refresh()
      onChanged?.()
      return true
    } catch (error) {
      toast.error(
        editingChunk
          ? t('knowledge.detail.chunkUpdateFailed')
          : t('knowledge.detail.chunkCreateFailed'),
        {
          description:
            error instanceof Error ? error.message : t('knowledge.common.errorHint'),
        },
      )
      return false
    }
  }

  /** 编辑检索向量提交(空串等价删除) */
  const handleVectorSubmit = async (vector: string): Promise<boolean> => {
    if (!vectorTarget) return false
    try {
      await knowledgeApi.updateChunkVector(kbId, vectorTarget.chunk_id, { vector })
      toast.success(
        vector.trim()
          ? t('knowledge.detail.vectorUpdated')
          : t('knowledge.detail.vectorDeleted'),
      )
      refresh()
      return true
    } catch (error) {
      toast.error(t('knowledge.detail.vectorUpdateFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
      return false
    }
  }

  /** 删除检索向量(置空) */
  const handleClearVector = async () => {
    if (!clearVectorTarget || busy) return
    setBusy(true)
    try {
      await knowledgeApi.clearChunkVector(kbId, clearVectorTarget.chunk_id)
      toast.success(t('knowledge.detail.vectorDeleted'))
      setClearVectorTarget(null)
      refresh()
    } catch (error) {
      toast.error(t('knowledge.detail.vectorDeleteFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
    } finally {
      setBusy(false)
    }
  }

  /** 删除分块 */
  const handleDeleteChunk = async () => {
    if (!deleteTarget || busy) return
    setBusy(true)
    try {
      await knowledgeApi.deleteChunk(kbId, deleteTarget.chunk_id)
      toast.success(t('knowledge.detail.chunkDeleted'))
      setDeleteTarget(null)
      refresh()
      onChanged?.()
    } catch (error) {
      toast.error(t('knowledge.detail.chunkDeleteFailed'), {
        description:
          error instanceof Error ? error.message : t('knowledge.common.errorHint'),
      })
    } finally {
      setBusy(false)
    }
  }

  const filename = detail?.filename ?? document.filename

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* 头部: 返回 + 文档信息 + 刷新(固定, 不随内容滚动) */}
      <div className="shrink-0 border-b bg-card/90 px-6 py-3 backdrop-blur">
        <div className="mx-auto flex w-full max-w-4xl items-center gap-3">
          {/* 侧边栏展开/收起按钮: 左上角常驻 */}
          <SidebarTrigger className="cursor-pointer shrink-0" />
          <Button
            size="icon-sm"
            variant="ghost"
            className="cursor-pointer"
            title={t('knowledge.detail.back')}
            onClick={onBack}
          >
            <ArrowLeft />
          </Button>
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <FileText className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-semibold" title={filename}>
              {filename}
            </h1>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
              <span>
                {t('knowledge.common.charCount', {
                  count: (detail?.char_count ?? document.char_count).toLocaleString(),
                })}
              </span>
              <span aria-hidden>·</span>
              <span>{t('knowledge.common.chunkTotal', { count: total })}</span>
              <span className="hidden sm:inline" aria-hidden>·</span>
              <span className="hidden sm:inline">
                {t('knowledge.detail.importedAt', {
                  time: formatTime(detail?.created_at ?? document.created_at),
                })}
              </span>
            </p>
          </div>
          <Button
            size="icon-sm"
            variant="ghost"
            className="cursor-pointer"
            title={refreshing ? t('knowledge.common.refreshing') : t('knowledge.common.refresh')}
            disabled={refreshing}
            onClick={() => void handleManualRefresh()}
          >
            <RefreshIcon spinning={refreshing} />
          </Button>
        </div>
      </div>

      {/* 内容区(内部滚动) */}
      <RefreshableContent
        refreshing={refreshing}
        className="min-h-0 flex-1"
        contentClassName="h-full overflow-y-auto px-6 py-5"
      >
        <div className="mx-auto flex w-full max-w-4xl flex-col gap-4">
          {detailLoading && !detail ? (
            <p className="py-6 text-sm text-muted-foreground">{t('common.loading')}</p>
          ) : (
            <>
              {/* 文档原文 */}
              <div className="overflow-hidden rounded-xl border bg-card shadow-sm">
                <div className="flex items-center gap-2 border-b bg-muted/70 px-4 py-2.5 text-sm font-medium">
                  <FileText className="h-4 w-4 text-muted-foreground" />
                  {t('knowledge.detail.original')}
                </div>
                {detail && detail.content ? (
                  <pre className="max-h-[45vh] overflow-y-auto whitespace-pre-wrap break-words bg-muted px-4 py-3 font-mono text-xs leading-relaxed text-foreground">
                    {detail.content}
                  </pre>
                ) : (
                  <p className="px-4 py-6 text-sm text-muted-foreground">
                    {t('knowledge.detail.originalEmpty')}
                  </p>
                )}
              </div>

              {/* 分块列表 */}
              <div className="overflow-hidden rounded-xl border bg-card shadow-sm">
                <div className="flex items-center justify-between border-b bg-muted/70 px-4 py-2.5">
                  <span className="flex items-center gap-2 text-sm font-medium">
                    <Layers className="h-4 w-4 text-muted-foreground" />
                    {t('knowledge.detail.chunks')}
                    <Badge variant="secondary" className="text-xs">
                      {total}
                    </Badge>
                  </span>
                  {!readOnly && (
                    <Button
                      size="xs"
                      className="cursor-pointer"
                      onClick={() => {
                        setEditingChunk(null)
                        setChunkFormOpen(true)
                      }}
                    >
                      <Plus />
                      {t('knowledge.chunk.createTitle')}
                    </Button>
                  )}
                </div>

                {/* 顶部翻页 + 每页条数(置顶, 免去滚到列表底部操作) */}
                {total > 0 && (
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-card px-4 py-1.5 text-xs text-muted-foreground">
                    <div className="flex items-center gap-2">
                      <span>{t('knowledge.detail.pageSizeLabel')}</span>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button
                            size="xs"
                            variant="outline"
                            className="cursor-pointer focus-visible:ring-0"
                          >
                            {pageSize}
                            <ChevronDown />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="start">
                          {PAGE_SIZE_OPTIONS.map((size) => (
                            <DropdownMenuItem
                              key={size}
                              className="cursor-pointer"
                              onClick={() => {
                                setPageSize(size)
                                setPage(1)
                              }}
                            >
                              {t('knowledge.detail.pageSizeOption', { size })}
                            </DropdownMenuItem>
                          ))}
                        </DropdownMenuContent>
                      </DropdownMenu>
                      <span>{t('knowledge.detail.pageUnit')}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span>
                        {t('knowledge.detail.pageStatus', {
                          page,
                          pages: totalPages,
                          total,
                        })}
                      </span>
                      <Button
                        size="icon-xs"
                        variant="outline"
                        className="cursor-pointer"
                        title={t('knowledge.common.prevPage')}
                        disabled={page <= 1}
                        onClick={() => setPage(page - 1)}
                      >
                        <ChevronLeft />
                      </Button>
                      <Button
                        size="icon-xs"
                        variant="outline"
                        className="cursor-pointer"
                        title={t('knowledge.common.nextPage')}
                        disabled={page >= totalPages}
                        onClick={() => setPage(page + 1)}
                      >
                        <ChevronRight />
                      </Button>
                    </div>
                  </div>
                )}

                {total === 0 && !chunksLoading ? (
                  <p className="px-4 py-6 text-sm text-muted-foreground">
                    {t('knowledge.detail.emptyChunks')}
                  </p>
                ) : chunksLoading ? (
                  <p className="px-4 py-6 text-sm text-muted-foreground">
                    {t('common.loading')}
                  </p>
                ) : (
                  chunks.map((chunk) => (
                    <div
                      key={chunk.chunk_id}
                      className="border-b px-4 py-3.5 transition-colors last:border-b-0 hover:bg-accent"
                    >
                      <div className="mb-2 flex items-center gap-2">
                        <Badge
                          variant="outline"
                          className="border-primary/30 bg-primary/5 text-xs font-semibold text-primary"
                        >
                          #{chunk.seq}
                        </Badge>
                        <span className="text-xs text-muted-foreground">
                          {t('knowledge.common.charCount', {
                            count: chunk.char_count.toLocaleString(),
                          })}
                        </span>
                        <span className="flex-1" />
                        {!readOnly && (
                          <>
                            <Button
                              size="icon-xs"
                              variant="ghost"
                              className="cursor-pointer text-muted-foreground"
                              title={t('knowledge.detail.editContent')}
                              onClick={() => {
                                setEditingChunk(chunk)
                                setChunkFormOpen(true)
                              }}
                            >
                              <Pencil />
                            </Button>
                            <Button
                              size="icon-xs"
                              variant="ghost"
                              className="cursor-pointer text-muted-foreground hover:text-destructive"
                              title={t('knowledge.detail.deleteChunk')}
                              onClick={() => setDeleteTarget(chunk)}
                            >
                              <Trash />
                            </Button>
                          </>
                        )}
                      </div>

                      {/* 分块正文: 左侧主题色描边 + 浅底, 与文档原文/向量区区分 */}
                      <div className="rounded-lg border-l-2 border-primary/40 bg-muted/80 px-3 py-2">
                        <pre className="whitespace-pre-wrap break-words text-sm leading-relaxed text-foreground">
                          {chunk.content}
                        </pre>
                      </div>

                      {/* 检索向量 */}
                      <div className="mt-2.5 rounded-lg border bg-muted px-3 py-2">
                        <div className="flex items-center gap-2">
                          <span className="inline-flex items-center gap-1 rounded-md bg-muted/80 px-1.5 py-0.5 text-xs font-medium text-muted-foreground">
                            <Hash className="h-3 w-3" />
                            {t('knowledge.detail.vector')}
                          </span>
                          <span className="flex-1" />
                          {!readOnly && (
                            <>
                              <Button
                                size="xs"
                                variant="ghost"
                                className="cursor-pointer"
                                onClick={() => setVectorTarget(chunk)}
                              >
                                <Pencil />
                                {t('knowledge.detail.editVector')}
                              </Button>
                              {chunk.search_vector && (
                                <Button
                                  size="xs"
                                  variant="ghost"
                                  className="cursor-pointer text-muted-foreground hover:text-destructive"
                                  onClick={() => setClearVectorTarget(chunk)}
                                >
                                  <Trash />
                                  {t('knowledge.detail.deleteVector')}
                                </Button>
                              )}
                            </>
                          )}
                        </div>
                        {chunk.search_vector ? (
                          <pre className="mt-1.5 max-h-24 overflow-y-auto whitespace-pre-wrap break-words rounded-md border bg-card px-2 py-1.5 font-mono text-xs leading-relaxed text-muted-foreground">
                            {chunk.search_vector}
                          </pre>
                        ) : (
                          <p className="mt-1.5 text-xs text-warning-600 dark:text-warning-400">
                            {t('knowledge.detail.vectorEmpty')}
                          </p>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </>
          )}
        </div>
      </RefreshableContent>

      {/* 新增/编辑分块内容 */}
      {!readOnly && (
        <>
          <ChunkFormDialog
            open={chunkFormOpen}
            onOpenChange={setChunkFormOpen}
            editing={editingChunk}
            onSubmit={handleChunkSubmit}
          />

          {/* 编辑检索向量 */}
          <ChunkVectorDialog
            open={!!vectorTarget}
            onOpenChange={(open) => {
              if (!open) setVectorTarget(null)
            }}
            chunk={vectorTarget}
            onSubmit={handleVectorSubmit}
          />

          {/* 删除分块确认 */}
          <ConfirmDialog
            open={!!deleteTarget}
            onOpenChange={(open) => {
              if (!open) setDeleteTarget(null)
            }}
            title={t('knowledge.detail.deleteConfirm.title')}
            description={t('knowledge.detail.deleteConfirm.description', {
              seq: deleteTarget?.seq ?? '',
            })}
            confirmText={t('common.confirmDelete')}
            loading={busy}
            onConfirm={() => void handleDeleteChunk()}
          />

          {/* 删除向量确认 */}
          <ConfirmDialog
            open={!!clearVectorTarget}
            onOpenChange={(open) => {
              if (!open) setClearVectorTarget(null)
            }}
            title={t('knowledge.detail.clearVector.title')}
            description={t('knowledge.detail.clearVector.description', {
              seq: clearVectorTarget?.seq ?? '',
            })}
            confirmText={t('common.confirmDelete')}
            loading={busy}
            onConfirm={() => void handleClearVector()}
          />
        </>
      )}
    </div>
  )
}
