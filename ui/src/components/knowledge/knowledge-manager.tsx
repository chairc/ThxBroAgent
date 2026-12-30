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
import { BookOpen, LayoutGrid, Plus } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { RefreshableContent } from '@/components/ui/refreshable-content'
import { RefreshIcon } from '@/components/ui/refresh-icon'
import { SidebarTrigger, HEADER_SIDEBAR_TRIGGER_CLASS } from '@/components/ui/sidebar'
import { AssetNoPermission } from '@/components/asset-permission-gate'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import { useRefresh } from '@/hooks/use-refresh'
import { useI18n } from '@/i18n/provider'
import { knowledgeApi } from '@/lib/api/knowledge'
import type {
  KnowledgeBase,
  KnowledgeDocument,
  ListKnowledgeBaseData,
} from '@/lib/api/types'
import { useMotion } from '@/providers/motion-provider'
import { KnowledgeRightPane, type KnowledgeUpdateFormData } from './knowledge-manager-views'
import { toast } from 'sonner'

/**
 * 知识库管理面板
 *
 * 左右布局:
 *  - 左侧: 知识库列表(切换选中/新建)
 *  - 右侧: 统一承载新建向导、知识库详情管理、设置编辑与文档详情, 全部内嵌展示
 *
 * 数据加载约定: effect体内零同步setState(React推荐模式),
 * 所有setState均位于promise回调或事件处理器中, 请求以序号ref做过期结果守卫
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
  }, [canRead, activeKbId, t])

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
  }, [canRead, applyKnowledgeBaseList, t])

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

  /** 新建向导完成: 退出向导并刷新列表与文档 */
  const handleKbCreated = async (kbId: string) => {
    setCreating(false)
    setActiveKbId(kbId)
    await loadKnowledgeBases()
    await refreshDocuments(kbId)
  }

  /** 切换到某个知识库(退出新建/编辑/导入/详情子视图) */
  const selectKnowledgeBase = (kbId: string) => {
    setCreating(false)
    setEditing(null)
    setImportOpen(false)
    setDetailDoc(null)
    setActiveKbId(kbId)
  }

  /** 编辑知识库提交(含检索配置和分块参数) */
  const handleFormSubmit = async (data: KnowledgeUpdateFormData): Promise<boolean> => {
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
        <KnowledgeRightPane
          canWrite={canWrite}
          motionEnabled={motionEnabled}
          creating={creating}
          editing={editing}
          detailDoc={detailDoc}
          activeKb={activeKb}
          kbs={kbs}
          visibleDocs={visibleDocs}
          docsLoading={docsLoading}
          docCharCount={docCharCount}
          docChunkCount={docChunkCount}
          importOpen={importOpen}
          togglingKbId={togglingKbId}
          onCancelCreate={() => setCreating(false)}
          onCreated={handleKbCreated}
          onFormSubmit={handleFormSubmit}
          onCancelEdit={() => setEditing(null)}
          onCloseDetail={() => setDetailDoc(null)}
          onRefreshDocuments={refreshDocuments}
          onSelectKb={selectKnowledgeBase}
          onCreate={() => setCreating(true)}
          onBackToAll={() => setActiveKbId(null)}
          onEdit={(kb) => setEditing(kb)}
          onToggleEnabled={handleToggleEnabled}
          onRequestDelete={(kb) => setKbDeleteTarget(kb)}
          onToggleImport={() => setImportOpen((open) => !open)}
          onImportClose={() => setImportOpen(false)}
          onImport={handleImport}
          onSelectDoc={(doc) => setDetailDoc(doc)}
          onRequestDeleteDoc={(doc) => setDocDeleteTarget(doc)}
        />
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
