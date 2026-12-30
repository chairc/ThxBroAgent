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
 * 新建知识库向导的分步视图与分段预览控制器
 *
 * 承载三步向导各自的展示内容(文件列表、分段配置与预览、处理进度),
 * 以及第 2 步分段配置状态与分块预览请求; 主组件仅保留跨步骤流程与文件读取
 */
import { useEffect, useRef, useState } from 'react'
import type { Dispatch, DragEvent, ReactNode, RefObject, SetStateAction } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Database,
  Eye,
  FileText,
  Layers,
  Loader2,
  Search,
  Sparkles,
  Upload,
  X,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Badge } from '@/components/ui/badge'
import {
  SegmentedControl,
  type SegmentedControlOption,
} from '@/components/ui/segmented-control'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { knowledgeApi } from '@/lib/api/knowledge'
import type { KnowledgePreviewChunk } from '@/lib/api/types'
import {
  BINARY_EXTENSIONS,
  TEXT_EXTENSION_GROUPS,
} from './document-import-dialog'

const ALL_EXTENSIONS = [
  ...Object.values(TEXT_EXTENSION_GROUPS).flat(),
  ...BINARY_EXTENSIONS,
]

/** 知识库图标候选 */
export const ICON_OPTIONS = ['📘', '📗', '📙', '📚', '🧠', '🗂️', '💡', '🔧']

/** 预处理规则 */
const PREPROCESS_RULES = [
  {
    value: 'remove_extra_spaces',
    labelKey: 'knowledge.wizard.rules.removeSpaces',
  },
  {
    value: 'remove_urls_emails',
    labelKey: 'knowledge.wizard.rules.removeUrlsEmails',
  },
] as const

/** 预览每页块数上限 */
const PREVIEW_PAGE_SIZE = 20
/** 单次预览最多拉取的块数(总计最多预览 100 块) */
const PREVIEW_FETCH_LIMIT = 100

export type WizardStep = 1 | 2 | 3
export type WizardChunkMode = 'general' | 'parent_child'
export type WizardParentChildMode = 'paragraph' | 'fulltext'
export type WizardIndexMethod = 'high_quality' | 'economy'
export type WizardRetrievalMode = 'vector' | 'fulltext' | 'hybrid'
export type WizardEffectiveRetrievalMode = WizardRetrievalMode | 'keyword'

export type WizardFileItem = {
  id: string
  filename: string
  content: string
  encoding: 'text' | 'base64'
  size: number
}

export type WizardProgressItem = {
  filename: string
  status: 'pending' | 'uploading' | 'success' | 'error'
  error?: string
}

/** 第 2 步分段配置状态与派生值 */
export type WizardChunkConfig = Readonly<{
  chunkMode: WizardChunkMode
  setChunkMode: Dispatch<SetStateAction<WizardChunkMode>>
  parentChildMode: WizardParentChildMode
  setParentChildMode: Dispatch<SetStateAction<WizardParentChildMode>>
  delimiter: string
  setDelimiter: Dispatch<SetStateAction<string>>
  chunkSize: number
  setChunkSize: Dispatch<SetStateAction<number>>
  chunkOverlap: number
  setChunkOverlap: Dispatch<SetStateAction<number>>
  preprocessRules: string[]
  toggleRule: (value: string) => void
  indexMethod: WizardIndexMethod
  setIndexMethod: Dispatch<SetStateAction<WizardIndexMethod>>
  retrievalMode: WizardRetrievalMode
  setRetrievalMode: Dispatch<SetStateAction<WizardRetrievalMode>>
  embeddingBaseUrl: string
  setEmbeddingBaseUrl: Dispatch<SetStateAction<string>>
  embeddingModel: string
  setEmbeddingModel: Dispatch<SetStateAction<string>>
  embeddingDim: number
  setEmbeddingDim: Dispatch<SetStateAction<number>>
  topK: number
  setTopK: Dispatch<SetStateAction<number>>
  threshold: number
  setThreshold: Dispatch<SetStateAction<number>>
  rerankModel: string
  setRerankModel: Dispatch<SetStateAction<string>>
  /** 父子分段不支持经济模式 */
  effectiveIndexMethod: WizardIndexMethod
  effectiveRetrievalMode: WizardEffectiveRetrievalMode
  /** 当前分段配置签名, 与预览时签名不一致说明预览已过期 */
  configSignature: string
}>

/** 第 2 步分块预览状态与操作 */
export type WizardChunkPreview = Readonly<{
  chunks: KnowledgePreviewChunk[]
  total: number
  truncated: boolean
  loading: boolean
  error: string
  page: number
  /** 预览结果是否落后于当前分段配置 */
  stale: boolean
  setPage: Dispatch<SetStateAction<number>>
  /** 按当前配置手动触发预览 */
  handlePreview: () => Promise<void>
}>

/** 预览区正文展示状态 */
export type PreviewBodyState = 'error' | 'loading' | 'empty' | 'chunks'

/** 将界面展示的 `\n` / `\t` 转义为真实分隔符 */
export function decodeDelimiter(value: string): string {
  return value.replace(/\\n/g, '\n').replace(/\\t/g, '\t')
}

/**
 * 生成当前分段配置签名
 */
export function buildChunkConfigSignature(input: {
  chunkMode: WizardChunkMode
  parentChildMode: WizardParentChildMode
  delimiter: string
  chunkSize: number
  chunkOverlap: number
  preprocessRules: string[]
  effectiveIndexMethod: WizardIndexMethod
}): string {
  return JSON.stringify([
    input.chunkMode,
    input.parentChildMode,
    input.delimiter,
    input.chunkSize,
    input.chunkOverlap,
    input.preprocessRules,
    input.effectiveIndexMethod,
  ])
}

/**
 * 计算预览分页与当前页块
 *
 * Args:
 *   chunks: 预览块列表
 *   page: 当前页码(从 1 开始)
 *
 * Returns:
 *   总页数与当前页块列表
 */
export function buildPreviewPagination(
  chunks: KnowledgePreviewChunk[],
  page: number,
): { pages: number; pageChunks: KnowledgePreviewChunk[] } {
  const pages = Math.max(1, Math.ceil(chunks.length / PREVIEW_PAGE_SIZE))
  const pageChunks = chunks.slice(
    (page - 1) * PREVIEW_PAGE_SIZE,
    page * PREVIEW_PAGE_SIZE,
  )
  return { pages, pageChunks }
}

/**
 * 解析预览正文展示状态
 *
 * Args:
 *   error: 预览错误文案
 *   loading: 是否正在加载预览
 *   chunkCount: 预览块数量
 *
 * Returns:
 *   优先展示错误, 其次加载态、空态, 最后为分块列表
 */
export function resolvePreviewBodyState(
  error: string,
  loading: boolean,
  chunkCount: number,
): PreviewBodyState {
  if (error) return 'error'
  if (loading) return 'loading'
  if (chunkCount === 0) return 'empty'
  return 'chunks'
}

/**
 * 解析分段配置摘要徽标文案键
 *
 * Args:
 *   chunkMode: 分段模式
 *   parentChildMode: 父子分段模式
 *
 * Returns:
 *   基础文案键与可选后缀文案键
 */
export function resolveChunkSummaryLabels(
  chunkMode: WizardChunkMode,
  parentChildMode: WizardParentChildMode,
): { base: MessageKey; suffix: MessageKey | null } {
  if (chunkMode === 'parent_child') {
    return {
      base: 'knowledge.wizard.summary.chunkParentChild',
      suffix:
        parentChildMode === 'fulltext'
          ? 'knowledge.wizard.summary.fulltextSuffix'
          : 'knowledge.wizard.summary.paragraphSuffix',
    }
  }
  return { base: 'knowledge.wizard.summary.chunkGeneral', suffix: null }
}

/**
 * 解析索引方式摘要文案键
 */
export function resolveIndexSummaryKey(method: WizardIndexMethod): MessageKey {
  return method === 'economy'
    ? 'knowledge.common.index.economy'
    : 'knowledge.common.index.highQuality'
}

/**
 * 解析检索方式摘要文案键
 */
export function resolveRetrievalSummaryKey(
  mode: WizardEffectiveRetrievalMode,
): MessageKey {
  if (mode === 'vector') return 'knowledge.common.retrieval.vector'
  if (mode === 'fulltext') return 'knowledge.common.retrieval.fulltext'
  if (mode === 'keyword') return 'knowledge.common.retrieval.keyword'
  return 'knowledge.common.retrieval.hybrid'
}

/** 管理第 2 步分段配置状态与派生值 */
export function useKnowledgeChunkConfig(): WizardChunkConfig {
  const [chunkMode, setChunkMode] = useState<WizardChunkMode>('general')
  const [parentChildMode, setParentChildMode] = useState<WizardParentChildMode>('paragraph')
  const [delimiter, setDelimiter] = useState('\\n')
  const [chunkSize, setChunkSize] = useState(1024)
  const [chunkOverlap, setChunkOverlap] = useState(50)
  const [preprocessRules, setPreprocessRules] = useState<string[]>([])
  const [indexMethod, setIndexMethod] = useState<WizardIndexMethod>('high_quality')
  const [retrievalMode, setRetrievalMode] = useState<WizardRetrievalMode>('hybrid')
  const [embeddingBaseUrl, setEmbeddingBaseUrl] = useState('')
  const [embeddingModel, setEmbeddingModel] = useState('')
  const [embeddingDim, setEmbeddingDim] = useState(768)
  const [topK, setTopK] = useState(3)
  const [threshold, setThreshold] = useState(0.5)
  const [rerankModel, setRerankModel] = useState('')

  // 父子分段不支持经济模式
  const effectiveIndexMethod =
    chunkMode === 'parent_child' ? 'high_quality' : indexMethod
  const effectiveRetrievalMode: WizardEffectiveRetrievalMode =
    effectiveIndexMethod === 'economy' ? 'keyword' : retrievalMode
  const configSignature = buildChunkConfigSignature({
    chunkMode,
    parentChildMode,
    delimiter,
    chunkSize,
    chunkOverlap,
    preprocessRules,
    effectiveIndexMethod,
  })

  const toggleRule = (value: string) => {
    setPreprocessRules((prev) =>
      prev.includes(value) ? prev.filter((r) => r !== value) : [...prev, value]
    )
  }

  return {
    chunkMode,
    setChunkMode,
    parentChildMode,
    setParentChildMode,
    delimiter,
    setDelimiter,
    chunkSize,
    setChunkSize,
    chunkOverlap,
    setChunkOverlap,
    preprocessRules,
    toggleRule,
    indexMethod,
    setIndexMethod,
    retrievalMode,
    setRetrievalMode,
    embeddingBaseUrl,
    setEmbeddingBaseUrl,
    embeddingModel,
    setEmbeddingModel,
    embeddingDim,
    setEmbeddingDim,
    topK,
    setTopK,
    threshold,
    setThreshold,
    rerankModel,
    setRerankModel,
    effectiveIndexMethod,
    effectiveRetrievalMode,
    configSignature,
  }
}

/**
 * 管理第 2 步分块预览状态与请求
 *
 * Args:
 *   previewFile: 预览源文件(第一个成功读取的文件)
 *   config: 当前分段配置
 *
 * Returns:
 *   预览状态与手动预览操作
 */
export function useKnowledgeChunkPreview({
  previewFile,
  config,
}: {
  previewFile: WizardFileItem | undefined
  config: WizardChunkConfig
}): WizardChunkPreview {
  const { t } = useI18n()
  const {
    chunkMode,
    parentChildMode,
    delimiter,
    preprocessRules,
    chunkSize,
    chunkOverlap,
    effectiveIndexMethod,
    configSignature,
  } = config

  // 预览: 仅在点击「预览块」时刷新; 拉取上限 100 块, 前端每页 20 块分页展示
  const [chunks, setChunks] = useState<KnowledgePreviewChunk[]>([])
  const [total, setTotal] = useState(0)
  const [truncated, setTruncated] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [page, setPage] = useState(1)
  const [signature, setSignature] = useState<string | null>(null)
  const seqRef = useRef(0)

  // 卸载时使未完成的预览请求失效
  useEffect(() => {
    return () => {
      seqRef.current += 1
    }
  }, [])

  /** 按当前配置生成预览(手动触发, 不随配置变化自动刷新) */
  const handlePreview = async () => {
    if (!previewFile || loading) return
    const seq = ++seqRef.current
    setLoading(true)
    setError('')
    try {
      const data = await knowledgeApi.previewChunks({
        filename: previewFile.filename,
        content: previewFile.content,
        encoding: previewFile.encoding,
        chunk_mode: chunkMode,
        parent_child_mode: parentChildMode,
        chunk_delimiter: decodeDelimiter(delimiter),
        preprocessing_rules: preprocessRules,
        chunk_size: chunkSize,
        chunk_overlap: chunkOverlap,
        index_method: effectiveIndexMethod,
        limit: PREVIEW_FETCH_LIMIT,
      })
      if (seq !== seqRef.current) return
      setChunks(data.chunks)
      setTotal(data.total)
      setTruncated(data.truncated)
      setPage(1)
      setSignature(configSignature)
    } catch (err) {
      if (seq !== seqRef.current) return
      setError(err instanceof Error ? err.message : t('knowledge.wizard.preview.failed'))
      setChunks([])
      setSignature(null)
    } finally {
      if (seq === seqRef.current) setLoading(false)
    }
  }

  const stale = signature !== null && signature !== configSignature

  return {
    chunks,
    total,
    truncated,
    loading,
    error,
    page,
    stale,
    setPage,
    handlePreview,
  }
}

/** 配置分组卡片(统一各配置大类的边框与留白) */
function SectionCard({
  icon,
  title,
  description,
  children,
}: {
  icon: ReactNode
  title: string
  description?: string
  children: ReactNode
}) {
  return (
    <section className="rounded-xl border bg-card p-4">
      <div className="mb-3 flex items-start gap-2">
        <span className="mt-0.5 shrink-0 text-muted-foreground">{icon}</span>
        <div className="min-w-0">
          <h3 className="text-sm font-medium">{title}</h3>
          {description && (
            <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>
          )}
        </div>
      </div>
      <div className="flex flex-col gap-3">{children}</div>
    </section>
  )
}

/** 步骤 1: 上传文件(批量) */
export function KnowledgeWizardFilesStep({
  step,
  files,
  dragOver,
  setDragOver,
  fileInputRef,
  onDrop,
  addFiles,
  setFiles,
  errorText,
}: {
  step: WizardStep
  files: WizardFileItem[]
  dragOver: boolean
  setDragOver: Dispatch<SetStateAction<boolean>>
  fileInputRef: RefObject<HTMLInputElement | null>
  onDrop: (e: DragEvent) => void
  addFiles: (fileList: FileList | File[]) => Promise<void>
  setFiles: Dispatch<SetStateAction<WizardFileItem[]>>
  errorText: string
}) {
  const { t } = useI18n()
  if (step !== 1) return null

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-3">
        <div
          onDrop={onDrop}
          onDragOver={(e) => {
            e.preventDefault()
            setDragOver(true)
          }}
          onDragLeave={() => setDragOver(false)}
          className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-3 py-12 text-sm text-muted-foreground transition-colors hover:bg-accent ${
            dragOver ? 'border-primary bg-accent' : ''
          }`}
          onClick={() => fileInputRef.current?.click()}
        >
          <Upload className={`h-9 w-9 ${dragOver ? 'text-primary' : ''}`} />
          <span>{t('knowledge.common.dropHint')}</span>
          <span className="text-xs">{t('knowledge.wizard.supportedFormats')}</span>
        </div>
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept={ALL_EXTENSIONS.join(',')}
          className="hidden"
          onChange={(e) => {
            if (e.target.files && e.target.files.length > 0) void addFiles(e.target.files)
            e.target.value = ''
          }}
        />
        {files.length > 0 && (
          <div className="overflow-hidden rounded-xl border bg-card">
            <div className="flex items-center justify-between border-b px-3 py-2 text-sm font-medium">
              <span>{t('knowledge.wizard.selectedFiles')}</span>
              <Badge variant="secondary" className="text-xs">
                {files.length}
              </Badge>
            </div>
            <div className="flex max-h-72 flex-col overflow-y-auto">
              {files.map((file) => (
                <div
                  key={file.id}
                  className="flex items-center gap-2 border-b px-3 py-2 text-sm last:border-b-0"
                >
                  <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="min-w-0 flex-1 truncate" title={file.filename}>
                    {file.filename}
                  </span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {file.size > 1024 ? `${(file.size / 1024).toFixed(1)} KB` : `${file.size} B`}
                  </span>
                  <button
                    type="button"
                    className="cursor-pointer text-muted-foreground hover:text-destructive"
                    onClick={() => setFiles((prev) => prev.filter((f) => f.id !== file.id))}
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
        {errorText && <p className="text-xs text-destructive">{errorText}</p>}
      </div>
    </div>
  )
}

/** 步骤 2 右栏: 分块预览(固定高度, 内部滚动 + 分页) */
function WizardChunkPreviewPane({
  preview,
  previewFile,
}: {
  preview: WizardChunkPreview
  previewFile: WizardFileItem | undefined
}) {
  const { t } = useI18n()
  const {
    chunks: previewChunks,
    total: previewTotal,
    truncated: previewTruncated,
    loading: previewLoading,
    error: previewError,
    page: previewPage,
    stale: previewStale,
    setPage: setPreviewPage,
  } = preview
  const { pages: previewPages, pageChunks: previewPageChunks } =
    buildPreviewPagination(previewChunks, previewPage)
  const bodyState = resolvePreviewBodyState(
    previewError,
    previewLoading,
    previewChunks.length,
  )

  return (
    <div className="flex min-h-0 flex-col overflow-hidden rounded-xl border bg-card md:h-full">
      <div className="flex shrink-0 items-center justify-between gap-2 border-b px-3 py-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Eye className="h-4 w-4 text-muted-foreground" />
            {t('knowledge.wizard.preview.title')}
          </div>
          <p className="truncate text-xs text-muted-foreground" title={previewFile?.filename}>
            {t('knowledge.wizard.preview.sourceFile', { name: previewFile?.filename ?? '-' })}
          </p>
        </div>
        <span className="shrink-0 text-xs text-muted-foreground">
          {previewLoading
            ? t('knowledge.wizard.preview.generating')
            : previewChunks.length > 0
              ? t('knowledge.wizard.preview.total', { count: previewTotal })
              : t('knowledge.wizard.preview.notGenerated')}
        </span>
      </div>

      {previewStale && !previewLoading && (
        <p className="shrink-0 border-b bg-warning-500/10 px-3 py-1.5 text-xs text-warning-700 dark:text-warning-400">
          {t('knowledge.wizard.preview.stale')}
        </p>
      )}

      {previewChunks.length > 0 && (
        <div className="flex shrink-0 items-center justify-between gap-2 border-b bg-muted/30 px-3 py-1.5 text-xs text-muted-foreground">
          <span>
            {t('knowledge.wizard.preview.page', {
              page: previewPage,
              pages: previewPages,
              size: PREVIEW_PAGE_SIZE,
            })}
          </span>
          <div className="flex items-center gap-1">
            <Button
              size="icon-xs"
              variant="outline"
              className="cursor-pointer"
              title={t('knowledge.common.prevPage')}
              disabled={previewPage <= 1}
              onClick={() => setPreviewPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft />
            </Button>
            <Button
              size="icon-xs"
              variant="outline"
              className="cursor-pointer"
              title={t('knowledge.common.nextPage')}
              disabled={previewPage >= previewPages}
              onClick={() => setPreviewPage((p) => Math.min(previewPages, p + 1))}
            >
              <ChevronRight />
            </Button>
          </div>
        </div>
      )}

      <div className="h-[320px] overflow-y-auto p-2 md:h-auto md:min-h-0 md:flex-1">
        {bodyState === 'error' && (
          <p className="p-2 text-xs text-destructive">{previewError}</p>
        )}
        {bodyState === 'loading' && (
          <p className="p-2 text-xs text-muted-foreground">
            {t('knowledge.wizard.preview.generatingHint')}
          </p>
        )}
        {bodyState === 'empty' && (
          <div className="flex h-full flex-col items-center justify-center gap-1 px-4 text-center text-xs text-muted-foreground">
            <Eye className="h-6 w-6 opacity-40" />
            <p>{t('knowledge.wizard.preview.empty')}</p>
          </div>
        )}
        {bodyState === 'chunks' &&
          previewPageChunks.map((chunk) => (
            <div key={chunk.seq} className="mb-2 rounded-lg border bg-background p-2">
              <div className="mb-1 flex items-center gap-2 text-xs text-muted-foreground">
                <Badge variant="secondary" className="text-xs">
                  #{chunk.seq + 1}
                </Badge>
                <span>
                  {t('knowledge.common.charCount', { count: chunk.char_count })}
                </span>
              </div>
              <p className="whitespace-pre-wrap break-words text-xs leading-relaxed">
                {chunk.content}
              </p>
              {chunk.parent_content && chunk.parent_content !== chunk.content && (
                <details className="mt-1">
                  <summary className="cursor-pointer text-xs text-muted-foreground">
                    {t('knowledge.wizard.preview.viewParent')}
                  </summary>
                  <p className="mt-1 whitespace-pre-wrap break-words rounded bg-muted p-2 text-xs">
                    {chunk.parent_content}
                  </p>
                </details>
              )}
              {chunk.keywords && chunk.keywords.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1">
                  {chunk.keywords.map((kw) => (
                    <Badge key={kw} variant="outline" className="text-xs">
                      {kw}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          ))}
      </div>

      {previewTruncated && (
        <p className="shrink-0 border-t px-3 py-1.5 text-xs text-muted-foreground">
          {t('knowledge.wizard.preview.truncated', {
            total: previewTotal,
            limit: PREVIEW_FETCH_LIMIT,
          })}
        </p>
      )}
    </div>
  )
}

/** 步骤 2: 分段与清洗 + 预览 */
export function KnowledgeWizardChunkStep({
  step,
  config,
  preview,
  previewFile,
}: {
  step: WizardStep
  config: WizardChunkConfig
  preview: WizardChunkPreview
  previewFile: WizardFileItem | undefined
}) {
  const { t } = useI18n()
  const {
    chunkMode,
    setChunkMode,
    parentChildMode,
    setParentChildMode,
    delimiter,
    setDelimiter,
    chunkSize,
    setChunkSize,
    chunkOverlap,
    setChunkOverlap,
    preprocessRules,
    toggleRule,
    effectiveIndexMethod,
    setIndexMethod,
    retrievalMode,
    setRetrievalMode,
    embeddingBaseUrl,
    setEmbeddingBaseUrl,
    embeddingModel,
    setEmbeddingModel,
    embeddingDim,
    setEmbeddingDim,
    topK,
    setTopK,
    threshold,
    setThreshold,
    rerankModel,
    setRerankModel,
    effectiveRetrievalMode,
  } = config
  const { loading: previewLoading, handlePreview } = preview
  if (step !== 2) return null

  const CHUNK_MODE_OPTIONS: SegmentedControlOption<WizardChunkMode>[] = [
    { value: 'general', label: t('knowledge.wizard.option.general') },
    { value: 'parent_child', label: t('knowledge.wizard.option.parentChild') },
  ]
  const RETRIEVAL_OPTIONS: SegmentedControlOption<WizardRetrievalMode>[] = [
    { value: 'vector', label: t('knowledge.common.retrieval.vector') },
    { value: 'fulltext', label: t('knowledge.common.retrieval.fulltext') },
    { value: 'hybrid', label: t('knowledge.common.retrieval.hybrid') },
  ]
  const needsEmbedding =
    effectiveIndexMethod === 'high_quality' && effectiveRetrievalMode !== 'fulltext'

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:overflow-hidden md:px-6">
      <div className="mx-auto grid w-full max-w-4xl grid-cols-1 gap-4 md:h-full md:min-h-0 md:grid-cols-2 md:grid-rows-1">
        {/* 左: 配置(独立滚动) */}
        <div className="flex min-h-0 flex-col gap-3 md:overflow-y-auto md:pr-1">
          <SectionCard
            icon={<Layers className="h-4 w-4" />}
            title={t('knowledge.wizard.section.chunkSettings')}
          >
            <div className="flex flex-col gap-2">
              <Label>{t('knowledge.common.chunkModeLabel')}</Label>
              <SegmentedControl
                options={CHUNK_MODE_OPTIONS}
                value={chunkMode}
                onChange={setChunkMode}
                ariaLabel={t('knowledge.common.chunkModeLabel')}
              />
              {chunkMode === 'parent_child' && (
                <>
                  <SegmentedControl
                    options={[
                      { value: 'paragraph', label: t('knowledge.wizard.option.paragraph') },
                      { value: 'fulltext', label: t('knowledge.wizard.option.fulltext') },
                    ]}
                    value={parentChildMode}
                    onChange={setParentChildMode}
                    ariaLabel={t('knowledge.wizard.aria.parentChildMode')}
                  />
                  {parentChildMode === 'fulltext' && (
                    <p className="text-xs text-muted-foreground">
                      {t('knowledge.wizard.hint.fulltextParent')}
                    </p>
                  )}
                </>
              )}
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="wizard-delimiter">{t('knowledge.wizard.label.delimiter')}</Label>
                <Input
                  id="wizard-delimiter"
                  value={delimiter}
                  maxLength={16}
                  onChange={(e) => setDelimiter(e.target.value)}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="wizard-size">{t('knowledge.wizard.label.maxChunkSize')}</Label>
                <Input
                  id="wizard-size"
                  type="number"
                  min={100}
                  max={4000}
                  step={100}
                  value={chunkSize}
                  onChange={(e) => setChunkSize(Number(e.target.value))}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="wizard-overlap">{t('knowledge.wizard.label.chunkOverlap')}</Label>
                <Input
                  id="wizard-overlap"
                  type="number"
                  min={0}
                  max={500}
                  step={10}
                  value={chunkOverlap}
                  onChange={(e) => setChunkOverlap(Number(e.target.value))}
                />
              </div>
            </div>
            {/* 预览块: 配置调整后手动触发, 避免每次输入都请求服务端 */}
            <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/30 p-2">
              <Button
                size="sm"
                className="cursor-pointer"
                onClick={() => void handlePreview()}
                disabled={previewLoading || !previewFile}
              >
                {previewLoading ? (
                  <Loader2 className="animate-spin" />
                ) : (
                  <Eye />
                )}
                {previewLoading
                  ? t('knowledge.wizard.preview.generating')
                  : t('knowledge.wizard.preview.title')}
              </Button>
              <span className="text-xs text-muted-foreground">
                {t('knowledge.wizard.preview.hint', { count: PREVIEW_PAGE_SIZE })}
              </span>
            </div>
          </SectionCard>

          <SectionCard
            icon={<Sparkles className="h-4 w-4" />}
            title={t('knowledge.wizard.rules.title')}
            description={t('knowledge.wizard.rules.description')}
          >
            <div className="flex flex-col gap-2">
              {PREPROCESS_RULES.map((rule) => {
                const checked = preprocessRules.includes(rule.value)
                return (
                  <label
                    key={rule.value}
                    className={`flex cursor-pointer items-start gap-2 rounded-lg border px-2.5 py-2 text-sm transition-colors ${
                      checked
                        ? 'border-primary/40 bg-primary/5'
                        : 'hover:bg-muted/50'
                    }`}
                  >
                    <input
                      type="checkbox"
                      className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-primary"
                      checked={checked}
                      onChange={() => toggleRule(rule.value)}
                    />
                    <span>{t(rule.labelKey)}</span>
                  </label>
                )
              })}
            </div>
          </SectionCard>

          <SectionCard
            icon={<Database className="h-4 w-4" />}
            title={t('knowledge.wizard.index.title')}
          >
            <SegmentedControl
              options={
                chunkMode === 'parent_child'
                  ? [
                      {
                        value: 'high_quality' as const,
                        label: t('knowledge.wizard.index.highQualityShort'),
                      },
                    ]
                  : [
                      {
                        value: 'high_quality' as const,
                        label: t('knowledge.wizard.index.highQualityShort'),
                      },
                      {
                        value: 'economy' as const,
                        label: t('knowledge.wizard.index.economyShort'),
                      },
                    ]
              }
              value={effectiveIndexMethod}
              onChange={setIndexMethod}
              ariaLabel={t('knowledge.common.indexMethod')}
            />
            <p className="text-xs text-muted-foreground">
              {effectiveIndexMethod === 'economy'
                ? t('knowledge.wizard.index.economyDesc')
                : t('knowledge.wizard.index.highQualityDesc')}
            </p>
            {effectiveIndexMethod === 'high_quality' && (
              <div className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-3">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="wizard-embed-base-url">
                    {t('knowledge.common.ollamaBaseUrl')}
                  </Label>
                  <Input
                    id="wizard-embed-base-url"
                    value={embeddingBaseUrl}
                    placeholder="http://192.168.1.10:11434"
                    onChange={(e) => setEmbeddingBaseUrl(e.target.value)}
                  />
                  <p className="text-xs text-muted-foreground">
                    {t('knowledge.wizard.embedding.baseUrlHint')}
                  </p>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="wizard-embed-model">
                      {t('knowledge.common.embeddingModel')}
                    </Label>
                    <Input
                      id="wizard-embed-model"
                      value={embeddingModel}
                      placeholder={t('knowledge.wizard.embedding.modelPlaceholder')}
                      onChange={(e) => setEmbeddingModel(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="wizard-embed-dim">
                      {t('knowledge.common.embeddingDim')}
                    </Label>
                    <Input
                      id="wizard-embed-dim"
                      type="number"
                      min={64}
                      max={4096}
                      value={embeddingDim}
                      onChange={(e) => setEmbeddingDim(Number(e.target.value))}
                    />
                  </div>
                </div>
              </div>
            )}
          </SectionCard>

          <SectionCard
            icon={<Search className="h-4 w-4" />}
            title={t('knowledge.wizard.retrieval.title')}
          >
            {effectiveIndexMethod === 'economy' ? (
              <p className="text-xs text-muted-foreground">
                {t('knowledge.wizard.retrieval.economyFixed')}
              </p>
            ) : (
              <SegmentedControl
                options={RETRIEVAL_OPTIONS}
                value={retrievalMode}
                onChange={setRetrievalMode}
                ariaLabel={t('knowledge.common.retrievalMode')}
              />
            )}
            <div className="grid grid-cols-2 gap-3">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="wizard-topk">Top K</Label>
                <Input
                  id="wizard-topk"
                  type="number"
                  min={1}
                  max={10}
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="wizard-threshold">
                  {t('knowledge.wizard.retrieval.threshold', { value: threshold.toFixed(2) })}
                </Label>
                <Input
                  id="wizard-threshold"
                  type="range"
                  min={0}
                  max={100}
                  value={Math.round(threshold * 100)}
                  className="cursor-pointer"
                  onChange={(e) => setThreshold(Number(e.target.value) / 100)}
                />
              </div>
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="wizard-rerank">{t('knowledge.common.rerankModel')}</Label>
              <Input
                id="wizard-rerank"
                value={rerankModel}
                placeholder={t('knowledge.wizard.rerank.placeholder')}
                onChange={(e) => setRerankModel(e.target.value)}
              />
            </div>
            {needsEmbedding && (
              <span className="text-xs text-muted-foreground">
                {t('knowledge.wizard.retrieval.embeddingHint')}
              </span>
            )}
          </SectionCard>
        </div>

        {/* 右: 预览(固定高度, 内部滚动 + 分页) */}
        <WizardChunkPreviewPane preview={preview} previewFile={previewFile} />
      </div>
    </div>
  )
}

/** 步骤 3: 处理并完成 */
export function KnowledgeWizardFinishStep({
  step,
  config,
  files,
  name,
  setName,
  icon,
  setIcon,
  description,
  setDescription,
  processing,
  createdKbId,
  progress,
  errorText,
  allDone,
}: {
  step: WizardStep
  config: WizardChunkConfig
  files: WizardFileItem[]
  name: string
  setName: Dispatch<SetStateAction<string>>
  icon: string
  setIcon: Dispatch<SetStateAction<string>>
  description: string
  setDescription: Dispatch<SetStateAction<string>>
  processing: boolean
  createdKbId: string | null
  progress: WizardProgressItem[]
  errorText: string
  allDone: boolean
}) {
  const { t } = useI18n()
  const {
    chunkMode,
    parentChildMode,
    effectiveIndexMethod,
    effectiveRetrievalMode,
    topK,
    threshold,
  } = config
  if (step !== 3) return null

  const succeededCount = progress.filter((p) => p.status === 'success').length
  const failedCount = progress.filter((p) => p.status === 'error').length
  const chunkSummary = resolveChunkSummaryLabels(chunkMode, parentChildMode)
  const indexSummaryKey = resolveIndexSummaryKey(effectiveIndexMethod)
  const retrievalSummaryKey = resolveRetrievalSummaryKey(effectiveRetrievalMode)

  return (
    <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-4">
        <section className="rounded-xl border bg-card p-4">
          <h3 className="mb-3 text-sm font-medium">{t('knowledge.wizard.info.title')}</h3>
          <div className="flex flex-col gap-3">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="wizard-name">{t('knowledge.common.knowledgeBaseName')}</Label>
              <Input
                id="wizard-name"
                value={name}
                maxLength={50}
                autoFocus
                placeholder={t('knowledge.wizard.info.namePlaceholder')}
                onChange={(e) => setName(e.target.value)}
                disabled={processing || !!createdKbId}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label>{t('knowledge.wizard.info.icon')}</Label>
              <div className="flex flex-wrap items-center gap-1">
                {ICON_OPTIONS.map((option) => (
                  <button
                    key={option}
                    type="button"
                    onClick={() => setIcon(option)}
                    disabled={processing || !!createdKbId}
                    className={`flex h-8 w-8 cursor-pointer items-center justify-center rounded-md border text-lg ${
                      icon === option ? 'border-primary bg-accent' : 'hover:bg-accent'
                    }`}
                  >
                    {option}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="wizard-desc">{t('knowledge.wizard.info.description')}</Label>
              <Textarea
                id="wizard-desc"
                value={description}
                maxLength={500}
                rows={2}
                placeholder={t('knowledge.wizard.info.descriptionPlaceholder')}
                onChange={(e) => setDescription(e.target.value)}
                disabled={processing || !!createdKbId}
              />
            </div>
          </div>
        </section>

        {/* 配置摘要 */}
        <section className="rounded-xl border bg-card p-4">
          <h3 className="mb-3 text-sm font-medium">{t('knowledge.wizard.summary.title')}</h3>
          <div className="flex flex-wrap gap-1 text-xs text-muted-foreground">
            <Badge variant="outline">
              {t(chunkSummary.base)}
              {chunkSummary.suffix && t(chunkSummary.suffix)}
            </Badge>
            <Badge variant="outline">{t(indexSummaryKey)}</Badge>
            <Badge variant="outline">{t(retrievalSummaryKey)}</Badge>
            <Badge variant="outline">Top K {topK}</Badge>
            <Badge variant="outline">
              {t('knowledge.wizard.summary.threshold', { value: threshold.toFixed(2) })}
            </Badge>
            <Badge variant="outline">
              {t('knowledge.common.fileCount', { count: files.length })}
            </Badge>
          </div>
        </section>

        {/* 处理进度 */}
        {progress.length > 0 && (
          <section className="overflow-hidden rounded-xl border bg-card">
            <div className="border-b px-4 py-2.5 text-sm font-medium">
              {t('knowledge.wizard.progress.title', {
                done: succeededCount,
                total: progress.length,
              })}
              {failedCount > 0 && (
                <span className="ml-2 text-xs text-destructive">
                  {t('knowledge.wizard.progress.failed', { count: failedCount })}
                </span>
              )}
            </div>
            <div className="max-h-60 overflow-y-auto">
              {progress.map((item, idx) => (
                <div
                  key={`${item.filename}-${idx}`}
                  className="flex items-center gap-2 border-b px-4 py-1.5 text-sm last:border-b-0"
                >
                  <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                  <span className="min-w-0 flex-1 truncate">{item.filename}</span>
                  {item.status === 'pending' && (
                    <span className="text-xs text-muted-foreground">
                      {t('knowledge.wizard.progress.pending')}
                    </span>
                  )}
                  {item.status === 'uploading' && (
                    <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                  )}
                  {item.status === 'success' && (
                    <span className="text-xs text-success-600">
                      {t('knowledge.wizard.progress.success')}
                    </span>
                  )}
                  {item.status === 'error' && (
                    <span
                      className="max-w-[160px] truncate text-xs text-destructive"
                      title={item.error}
                    >
                      {item.error}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </section>
        )}

        {errorText && <p className="text-xs text-destructive">{errorText}</p>}
        {allDone && (
          <p className="text-sm text-muted-foreground">
            {t('knowledge.wizard.progress.done')}
          </p>
        )}
      </div>
    </div>
  )
}
