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
 * 知识库管理面板的右侧内容视图
 *
 * 承载未选中知识库时的空态与总览、选中知识库后的详情管理(头部操作、配置概览、文档列表),
 * 以及新建向导/设置表单/文档详情子视图的切换; 列表状态与请求仍由 KnowledgeManager 持有
 */
import type { CSSProperties } from 'react'
import {
  ArrowLeft,
  BookOpen,
  FileText,
  Files,
  Pencil,
  Plus,
  Power,
  Settings2,
  Trash,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { AssetReadonlyHint } from '@/components/asset-permission-gate'
import { resolveClientLocale } from '@/i18n/client'
import { useI18n } from '@/i18n/provider'
import { translate } from '@/i18n/translate'
import type { KnowledgeBase, KnowledgeDocument } from '@/lib/api/types'
import { DocumentDetailView } from './document-detail-view'
import { DocumentImportPanel } from './document-import-dialog'
import { KnowledgeCreateWizard } from './knowledge-create-wizard'
import { KnowledgeSettingsForm } from './knowledge-form-dialog'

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

/** 知识库设置表单提交数据 */
export type KnowledgeUpdateFormData = {
  name: string
  description: string
  icon: string
  retrieval_mode: string
  embedding_base_url: string
  embedding_model: string
  embedding_dim: number
  similarity_threshold: number
  chunk_size: number
  chunk_overlap: number
}

type KnowledgeOverviewPaneProps = Readonly<{
  kbs: KnowledgeBase[]
  canWrite: boolean
  motionEnabled: boolean
  /** 选中知识库进入详情 */
  onSelect: (kbId: string) => void
  /** 新建知识库 */
  onCreate: () => void
}>

/**
 * 知识库空态与总览视图
 *
 * Args:
 *   kbs: 知识库列表
 *   canWrite: 是否具备写权限
 *   motionEnabled: 是否开启动效
 *   onSelect: 选中知识库回调
 *   onCreate: 新建知识库回调
 */
function KnowledgeOverviewPane({
  kbs,
  canWrite,
  motionEnabled,
  onSelect,
  onCreate,
}: KnowledgeOverviewPaneProps) {
  const { t } = useI18n()

  if (kbs.length === 0) {
    return (
      <div className={`flex h-full flex-col items-center justify-center gap-3 px-6 text-center${motionEnabled ? ' motion-fade-up' : ''}`}>
        <BookOpen className="h-10 w-10 text-muted-foreground/40" />
        <div>
          <p className="text-sm font-medium">{t('knowledge.list.emptyTitle')}</p>
          <p className="mt-1 text-sm text-muted-foreground">
            {t('knowledge.list.emptyDescription')}
          </p>
        </div>
        {canWrite && (
          <Button className="cursor-pointer" onClick={onCreate}>
            <Plus />
            {t('knowledge.common.newKnowledgeBase')}
          </Button>
        )}
      </div>
    )
  }

  return (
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
              onClick={() => onSelect(kb.kb_id)}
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
                      <Badge variant="outline" className="shrink-0 text-xs">
                        {t('knowledge.common.disabled')}
                      </Badge>
                    )}
                  </div>
                </div>
              </div>
              <div className="flex flex-wrap gap-1">
                <Badge variant="outline" className="text-xs">
                  {chunkModeLabel(kb)}
                </Badge>
                <Badge variant="outline" className="text-xs">
                  {kb.index_method === 'economy'
                    ? t('knowledge.common.index.economy')
                    : t('knowledge.common.index.highQuality')}
                </Badge>
                <Badge variant="outline" className="text-xs">
                  {retrievalModeLabel(kb.retrieval_mode)}
                </Badge>
                <Badge variant="outline" className="text-xs">
                  {t('knowledge.common.chunkSizeBadge', { count: kb.chunk_size })}
                </Badge>
                <Badge variant="outline" className="text-xs">
                  Top K {kb.top_k}
                </Badge>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

type KnowledgeDetailHeaderProps = Readonly<{
  activeKb: KnowledgeBase
  canWrite: boolean
  togglingKbId: string | null
  onBack: () => void
  onEdit: (kb: KnowledgeBase) => void
  onToggleEnabled: (kb: KnowledgeBase) => void
  onRequestDelete: (kb: KnowledgeBase) => void
}>

/** 选中知识库的头部信息与写操作入口 */
function KnowledgeDetailHeader({
  activeKb,
  canWrite,
  togglingKbId,
  onBack,
  onEdit,
  onToggleEnabled,
  onRequestDelete,
}: KnowledgeDetailHeaderProps) {
  const { t } = useI18n()

  return (
    <div className="shrink-0 border-b px-4 py-4 md:px-6">
      <div className="mx-auto flex w-full max-w-4xl flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <Button
            size="icon-sm"
            variant="ghost"
            className="mt-0.5 shrink-0 cursor-pointer"
            title={t('knowledge.list.backToAll')}
            onClick={onBack}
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
              onClick={() => onEdit(activeKb)}
            >
              <Pencil />
              {t('knowledge.list.editSettings')}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="cursor-pointer"
              disabled={togglingKbId === activeKb.kb_id}
              onClick={() => void onToggleEnabled(activeKb)}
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
              onClick={() => onRequestDelete(activeKb)}
            >
              <Trash />
              {t('common.delete')}
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}

/** 知识库配置概览 */
function KnowledgeConfigOverview({ activeKb }: { activeKb: KnowledgeBase }) {
  const { t } = useI18n()

  return (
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
  )
}

type KnowledgeDocumentsSectionProps = Readonly<{
  activeKb: KnowledgeBase
  canWrite: boolean
  visibleDocs: KnowledgeDocument[]
  docsLoading: boolean
  docCharCount: number
  docChunkCount: number
  importOpen: boolean
  onToggleImport: () => void
  onImportClose: () => void
  onImport: (filename: string, content: string, encoding: 'text' | 'base64') => Promise<boolean>
  onSelectDoc: (doc: KnowledgeDocument) => void
  onRequestDeleteDoc: (doc: KnowledgeDocument) => void
}>

/** 知识库文档管理区(导入面板与文档列表) */
function KnowledgeDocumentsSection({
  activeKb,
  canWrite,
  visibleDocs,
  docsLoading,
  docCharCount,
  docChunkCount,
  importOpen,
  onToggleImport,
  onImportClose,
  onImport,
  onSelectDoc,
  onRequestDeleteDoc,
}: KnowledgeDocumentsSectionProps) {
  const { t } = useI18n()

  return (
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
            onClick={onToggleImport}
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
            onSubmit={onImport}
            onClose={onImportClose}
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
              onClick={() => onSelectDoc(doc)}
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
                onClick={() => onRequestDeleteDoc(doc)}
              >
                <Trash />
              </Button>
            )}
          </div>
        ))
      )}
    </section>
  )
}

type KnowledgeDetailPaneProps = Readonly<{
  activeKb: KnowledgeBase
  canWrite: boolean
  visibleDocs: KnowledgeDocument[]
  docsLoading: boolean
  docCharCount: number
  docChunkCount: number
  importOpen: boolean
  togglingKbId: string | null
  onBack: () => void
  onEdit: (kb: KnowledgeBase) => void
  onToggleEnabled: (kb: KnowledgeBase) => void
  onRequestDelete: (kb: KnowledgeBase) => void
  onToggleImport: () => void
  onImportClose: () => void
  onImport: (filename: string, content: string, encoding: 'text' | 'base64') => Promise<boolean>
  onSelectDoc: (doc: KnowledgeDocument) => void
  onRequestDeleteDoc: (doc: KnowledgeDocument) => void
}>

/** 选中知识库的详情管理视图 */
function KnowledgeDetailPane({
  activeKb,
  canWrite,
  visibleDocs,
  docsLoading,
  docCharCount,
  docChunkCount,
  importOpen,
  togglingKbId,
  onBack,
  onEdit,
  onToggleEnabled,
  onRequestDelete,
  onToggleImport,
  onImportClose,
  onImport,
  onSelectDoc,
  onRequestDeleteDoc,
}: KnowledgeDetailPaneProps) {
  return (
    <>
      {/* 知识库信息 + 管理操作(固定头部) */}
      <KnowledgeDetailHeader
        activeKb={activeKb}
        canWrite={canWrite}
        togglingKbId={togglingKbId}
        onBack={onBack}
        onEdit={onEdit}
        onToggleEnabled={onToggleEnabled}
        onRequestDelete={onRequestDelete}
      />

      {/* 管理内容(内部滚动区) */}
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
        <div className="mx-auto flex w-full max-w-4xl flex-col gap-4">
          <KnowledgeConfigOverview activeKb={activeKb} />
          <KnowledgeDocumentsSection
            activeKb={activeKb}
            canWrite={canWrite}
            visibleDocs={visibleDocs}
            docsLoading={docsLoading}
            docCharCount={docCharCount}
            docChunkCount={docChunkCount}
            importOpen={importOpen}
            onToggleImport={onToggleImport}
            onImportClose={onImportClose}
            onImport={onImport}
            onSelectDoc={onSelectDoc}
            onRequestDeleteDoc={onRequestDeleteDoc}
          />
        </div>
      </div>
    </>
  )
}

/** 知识库管理面板右侧内容区的属性 */
type KnowledgeRightPaneProps = Readonly<{
  canWrite: boolean
  motionEnabled: boolean
  creating: boolean
  editing: KnowledgeBase | null
  detailDoc: KnowledgeDocument | null
  activeKb: KnowledgeBase | null
  kbs: KnowledgeBase[]
  visibleDocs: KnowledgeDocument[]
  docsLoading: boolean
  docCharCount: number
  docChunkCount: number
  importOpen: boolean
  togglingKbId: string | null
  onCancelCreate: () => void
  onCreated: (kbId: string) => Promise<void>
  onFormSubmit: (data: KnowledgeUpdateFormData) => Promise<boolean>
  onCancelEdit: () => void
  onCloseDetail: () => void
  onRefreshDocuments: (kbId: string) => Promise<void>
  onSelectKb: (kbId: string) => void
  onCreate: () => void
  onBackToAll: () => void
  onEdit: (kb: KnowledgeBase) => void
  onToggleEnabled: (kb: KnowledgeBase) => void
  onRequestDelete: (kb: KnowledgeBase) => void
  onToggleImport: () => void
  onImportClose: () => void
  onImport: (filename: string, content: string, encoding: 'text' | 'base64') => Promise<boolean>
  onSelectDoc: (doc: KnowledgeDocument) => void
  onRequestDeleteDoc: (doc: KnowledgeDocument) => void
}>

/**
 * 按子视图优先级渲染右侧内容
 *
 * Args:
 *   props: 右侧内容区属性
 *
 * Returns:
 *   新建向导/设置表单/文档详情/总览/详情管理之一
 */
function renderRightPaneContent(props: KnowledgeRightPaneProps) {
  if (props.canWrite && props.creating) {
    return (
      <KnowledgeCreateWizard
        onCancel={props.onCancelCreate}
        onCreated={props.onCreated}
      />
    )
  }
  if (props.canWrite && props.editing) {
    return (
      <KnowledgeSettingsForm
        key={props.editing.kb_id}
        editing={props.editing}
        onSubmit={props.onFormSubmit}
        onCancel={props.onCancelEdit}
      />
    )
  }
  if (props.detailDoc && props.activeKb) {
    const activeKb = props.activeKb
    return (
      <DocumentDetailView
        kbId={activeKb.kb_id}
        document={props.detailDoc}
        readOnly={!props.canWrite}
        onBack={props.onCloseDetail}
        onChanged={() => void props.onRefreshDocuments(activeKb.kb_id)}
      />
    )
  }
  if (!props.activeKb) {
    return (
      <KnowledgeOverviewPane
        kbs={props.kbs}
        canWrite={props.canWrite}
        motionEnabled={props.motionEnabled}
        onSelect={props.onSelectKb}
        onCreate={props.onCreate}
      />
    )
  }
  return (
    <KnowledgeDetailPane
      activeKb={props.activeKb}
      canWrite={props.canWrite}
      visibleDocs={props.visibleDocs}
      docsLoading={props.docsLoading}
      docCharCount={props.docCharCount}
      docChunkCount={props.docChunkCount}
      importOpen={props.importOpen}
      togglingKbId={props.togglingKbId}
      onBack={props.onBackToAll}
      onEdit={props.onEdit}
      onToggleEnabled={props.onToggleEnabled}
      onRequestDelete={props.onRequestDelete}
      onToggleImport={props.onToggleImport}
      onImportClose={props.onImportClose}
      onImport={props.onImport}
      onSelectDoc={props.onSelectDoc}
      onRequestDeleteDoc={props.onRequestDeleteDoc}
    />
  )
}

/**
 * 知识库管理面板右侧内容区
 *
 * Args:
 *   props: 右侧内容区属性
 */
export function KnowledgeRightPane(props: KnowledgeRightPaneProps) {
  return (
    <>
      {!props.canWrite && <AssetReadonlyHint className="mx-4 mt-3" />}
      {renderRightPaneContent(props)}
    </>
  )
}
