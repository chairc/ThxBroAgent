'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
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
import { knowledgeApi } from '@/lib/api/knowledge'
import type { KnowledgePreviewChunk } from '@/lib/api/types'
import {
  BINARY_EXTENSIONS,
  TEXT_EXTENSION_GROUPS,
} from './document-import-dialog'

/** 二进制文件大小上限(对齐服务端 binary_extractors.MAX_RAW_BYTES) */
const MAX_BINARY_BYTES = 10 * 1024 * 1024

const TEXT_EXTENSIONS = Object.values(TEXT_EXTENSION_GROUPS).flat()
const ALL_EXTENSIONS = [...TEXT_EXTENSIONS, ...BINARY_EXTENSIONS]

/** 知识库图标候选 */
const ICON_OPTIONS = ['📘', '📗', '📙', '📚', '🧠', '🗂️', '💡', '🔧']

/** 预处理规则 */
const PREPROCESS_RULES = [
  { value: 'remove_extra_spaces', label: '替换掉连续的空格、换行符和制表符' },
  { value: 'remove_urls_emails', label: '删除所有 URL 和电子邮件地址' },
]

/** 预览每页块数上限 */
const PREVIEW_PAGE_SIZE = 20
/** 单次预览最多拉取的块数(总计最多预览 100 块) */
const PREVIEW_FETCH_LIMIT = 100

type Step = 1 | 2 | 3

interface FileItem {
  id: string
  filename: string
  content: string
  encoding: 'text' | 'base64'
  size: number
}

interface ProgressItem {
  filename: string
  status: 'pending' | 'uploading' | 'success' | 'error'
  error?: string
}

type KnowledgeCreateWizardProps = Readonly<{
  /** 创建并处理完成后回调(父组件刷新列表并选中) */
  onCreated: (kbId: string) => void | Promise<void>
  /** 取消创建, 返回知识库详情 */
  onCancel: () => void
}>

/** 将界面展示的 `\n` / `\t` 转义为真实分隔符 */
function decodeDelimiter(value: string): string {
  return value.replace(/\\n/g, '\n').replace(/\\t/g, '\t')
}

/** 配置分组卡片(统一各配置大类的边框与留白) */
function SectionCard({
  icon,
  title,
  description,
  children,
}: {
  icon: React.ReactNode
  title: string
  description?: string
  children: React.ReactNode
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

/**
 * 创建知识库三步向导(右侧内嵌面板, 非弹窗)
 *
 * 1. 上传文件(批量)
 * 2. 文本分段与清洗(分段设置 / 索引方式 / 检索设置 + 右侧手动触发预览)
 * 3. 处理并完成(显示处理进度, 编辑名称与头像, 保存知识库)
 */
export function KnowledgeCreateWizard({
  onCreated,
  onCancel,
}: KnowledgeCreateWizardProps) {
  const [step, setStep] = useState<Step>(1)

  // 步骤1: 文件
  const [files, setFiles] = useState<FileItem[]>([])
  const [dragOver, setDragOver] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // 步骤2: 分段与清洗
  const [chunkMode, setChunkMode] = useState<'general' | 'parent_child'>('general')
  const [parentChildMode, setParentChildMode] = useState<'paragraph' | 'fulltext'>('paragraph')
  const [delimiter, setDelimiter] = useState('\\n')
  const [chunkSize, setChunkSize] = useState(1024)
  const [chunkOverlap, setChunkOverlap] = useState(50)
  const [preprocessRules, setPreprocessRules] = useState<string[]>([])
  const [indexMethod, setIndexMethod] = useState<'high_quality' | 'economy'>('high_quality')
  const [retrievalMode, setRetrievalMode] = useState<'vector' | 'fulltext' | 'hybrid'>('hybrid')
  const [embeddingBaseUrl, setEmbeddingBaseUrl] = useState('')
  const [embeddingModel, setEmbeddingModel] = useState('')
  const [embeddingDim, setEmbeddingDim] = useState(768)
  const [topK, setTopK] = useState(3)
  const [threshold, setThreshold] = useState(0.5)
  const [rerankModel, setRerankModel] = useState('')

  // 预览: 仅在点击「预览块」时刷新; 拉取上限 200 块, 前端每页 20 块分页展示
  const [previewChunks, setPreviewChunks] = useState<KnowledgePreviewChunk[]>([])
  const [previewTotal, setPreviewTotal] = useState(0)
  const [previewTruncated, setPreviewTruncated] = useState(false)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewError, setPreviewError] = useState('')
  const [previewPage, setPreviewPage] = useState(1)
  const [previewSignature, setPreviewSignature] = useState<string | null>(null)
  const previewSeqRef = useRef(0)

  // 步骤3: 处理与命名
  const [name, setName] = useState('')
  const [icon, setIcon] = useState(ICON_OPTIONS[0])
  const [description, setDescription] = useState('')
  const [processing, setProcessing] = useState(false)
  const [progress, setProgress] = useState<ProgressItem[]>([])
  const [createdKbId, setCreatedKbId] = useState<string | null>(null)
  const [errorText, setErrorText] = useState('')

  // 父子分段不支持经济模式
  const effectiveIndexMethod =
    chunkMode === 'parent_child' ? 'high_quality' : indexMethod
  const effectiveRetrievalMode =
    effectiveIndexMethod === 'economy' ? 'keyword' : retrievalMode

  // 预览源文件: 第一个成功读取的文件
  const previewFile = files[0]

  // 当前分段配置签名: 与预览时签名不一致说明预览已过期
  const configSignature = JSON.stringify([
    chunkMode,
    parentChildMode,
    delimiter,
    chunkSize,
    chunkOverlap,
    preprocessRules,
    effectiveIndexMethod,
  ])
  const previewStale =
    previewSignature !== null && previewSignature !== configSignature

  const previewPages = Math.max(
    1,
    Math.ceil(previewChunks.length / PREVIEW_PAGE_SIZE),
  )
  const previewPageChunks = previewChunks.slice(
    (previewPage - 1) * PREVIEW_PAGE_SIZE,
    previewPage * PREVIEW_PAGE_SIZE,
  )

  // 卸载时使未完成的预览请求失效
  useEffect(() => {
    return () => {
      previewSeqRef.current += 1
    }
  }, [])

  /** 按当前配置生成预览(手动触发, 不随配置变化自动刷新) */
  const handlePreview = async () => {
    if (!previewFile || previewLoading) return
    const seq = ++previewSeqRef.current
    setPreviewLoading(true)
    setPreviewError('')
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
      if (seq !== previewSeqRef.current) return
      setPreviewChunks(data.chunks)
      setPreviewTotal(data.total)
      setPreviewTruncated(data.truncated)
      setPreviewPage(1)
      setPreviewSignature(configSignature)
    } catch (error) {
      if (seq !== previewSeqRef.current) return
      setPreviewError(error instanceof Error ? error.message : '预览失败')
      setPreviewChunks([])
      setPreviewSignature(null)
    } finally {
      if (seq === previewSeqRef.current) setPreviewLoading(false)
    }
  }

  /** ArrayBuffer→base64 */
  const arrayBufferToBase64 = (buffer: ArrayBuffer): string => {
    const bytes = new Uint8Array(buffer)
    const CHUNK = 0x8000
    let binary = ''
    for (let i = 0; i < bytes.length; i += CHUNK) {
      binary += String.fromCharCode(...bytes.subarray(i, i + CHUNK))
    }
    return btoa(binary)
  }

  /** 读取文件加入列表(不支持/超限的文件直接忽略并提示) */
  const addFiles = useCallback(async (fileList: FileList | File[]) => {
    const accepted: FileItem[] = []
    const rejected: string[] = []

    for (const file of Array.from(fileList)) {
      const lower = file.name.toLowerCase()
      const isText = TEXT_EXTENSIONS.some((ext) => lower.endsWith(ext))
      const isBinary = BINARY_EXTENSIONS.some((ext) => lower.endsWith(ext))
      if (!isText && !isBinary) {
        rejected.push(`${file.name}(格式不支持)`)
        continue
      }
      if (isBinary && file.size > MAX_BINARY_BYTES) {
        rejected.push(`${file.name}(超过${Math.floor(MAX_BINARY_BYTES / 1024 / 1024)}MB)`)
        continue
      }
      try {
        if (isBinary) {
          accepted.push({
            id: `${file.name}-${Date.now()}-${Math.random()}`,
            filename: file.name,
            content: arrayBufferToBase64(await file.arrayBuffer()),
            encoding: 'base64',
            size: file.size,
          })
        } else {
          accepted.push({
            id: `${file.name}-${Date.now()}-${Math.random()}`,
            filename: file.name,
            content: await file.text(),
            encoding: 'text',
            size: file.size,
          })
        }
      } catch {
        rejected.push(`${file.name}(读取失败)`)
      }
    }

    if (accepted.length > 0) {
      setFiles((prev) => [...prev, ...accepted])
    }
    if (rejected.length > 0) {
      setErrorText(`以下文件已跳过: ${rejected.join(', ')}`)
    } else {
      setErrorText('')
    }
  }, [])

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      setDragOver(false)
      if (e.dataTransfer.files.length > 0) void addFiles(e.dataTransfer.files)
    },
    [addFiles],
  )

  const toggleRule = (value: string) => {
    setPreprocessRules((prev) =>
      prev.includes(value) ? prev.filter((r) => r !== value) : [...prev, value]
    )
  }

  /** 步骤3: 创建知识库并批量导入文件 */
  const handleProcess = async () => {
    const trimmed = name.trim()
    if (!trimmed || files.length === 0 || processing) return
    setProcessing(true)
    setErrorText('')
    setProgress(
      files.map((f) => ({ filename: f.filename, status: 'pending' as const }))
    )

    let kbId = createdKbId
    try {
      if (!kbId) {
        const created = await knowledgeApi.createKnowledgeBase({
          name: trimmed,
          description: description.trim(),
          icon,
          chunk_mode: chunkMode,
          parent_child_mode: parentChildMode,
          chunk_delimiter: decodeDelimiter(delimiter),
          preprocessing_rules: preprocessRules,
          chunk_size: chunkSize,
          chunk_overlap: chunkOverlap,
          index_method: effectiveIndexMethod,
          retrieval_mode: effectiveRetrievalMode,
          embedding_base_url: embeddingBaseUrl.trim(),
          embedding_model: embeddingModel,
          embedding_dim: embeddingDim,
          similarity_threshold: threshold,
          top_k: topK,
          rerank_model: rerankModel,
        })
        kbId = created.kb_id
        setCreatedKbId(kbId)
      }

      for (let i = 0; i < files.length; i += 1) {
        const file = files[i]
        setProgress((prev) =>
          prev.map((p, idx) => (idx === i ? { ...p, status: 'uploading' } : p))
        )
        try {
          await knowledgeApi.importDocument(kbId, {
            filename: file.filename,
            content: file.content,
            encoding: file.encoding,
          })
          setProgress((prev) =>
            prev.map((p, idx) => (idx === i ? { ...p, status: 'success' } : p))
          )
        } catch (error) {
          setProgress((prev) =>
            prev.map((p, idx) =>
              idx === i
                ? {
                    ...p,
                    status: 'error',
                    error: error instanceof Error ? error.message : '导入失败',
                  }
                : p
            )
          )
        }
      }
    } catch (error) {
      setErrorText(error instanceof Error ? error.message : '创建知识库失败')
    } finally {
      setProcessing(false)
    }
  }

  const handleFinish = async () => {
    if (createdKbId) await onCreated(createdKbId)
  }

  const CHUNK_MODE_OPTIONS: SegmentedControlOption<'general' | 'parent_child'>[] = [
    { value: 'general', label: '通用' },
    { value: 'parent_child', label: '父子分段' },
  ]
  const RETRIEVAL_OPTIONS: SegmentedControlOption<'vector' | 'fulltext' | 'hybrid'>[] = [
    { value: 'vector', label: '向量检索' },
    { value: 'fulltext', label: '全文检索' },
    { value: 'hybrid', label: '混合检索' },
  ]

  const succeededCount = progress.filter((p) => p.status === 'success').length
  const failedCount = progress.filter((p) => p.status === 'error').length
  const allDone = progress.length > 0 && progress.every((p) => p.status === 'success' || p.status === 'error')
  const needsEmbedding = effectiveIndexMethod === 'high_quality' && effectiveRetrievalMode !== 'fulltext'

  const stepDescription =
    step === 1
      ? '第 1 步 / 共 3 步 · 上传文件, 支持批量'
      : step === 2
        ? '第 2 步 / 共 3 步 · 文本分段与清洗'
        : '第 3 步 / 共 3 步 · 处理并完成'

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* 头部: 标题 + 步骤指示(固定) */}
      <div className="shrink-0 border-b px-4 py-4 md:px-6">
        <div className="mx-auto w-full max-w-4xl">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h1 className="text-lg font-semibold">新建知识库</h1>
              <p className="mt-0.5 text-sm text-muted-foreground">{stepDescription}</p>
            </div>
            <Button
              size="icon-sm"
              variant="ghost"
              className="cursor-pointer"
              title="取消创建"
              disabled={processing}
              onClick={onCancel}
            >
              <X />
            </Button>
          </div>
          <div className="mt-3 flex items-center gap-2 text-xs">
            {[1, 2, 3].map((n) => (
              <div key={n} className="flex items-center gap-2">
                <span
                  className={`flex h-6 w-6 items-center justify-center rounded-full ${
                    step >= n ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground'
                  }`}
                >
                  {n}
                </span>
                {n < 3 && <span className={`h-px w-8 ${step > n ? 'bg-primary' : 'bg-border'}`} />}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 内容区(独立滚动, 底部按钮常驻) */}
      {step === 1 && (
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
          <div className="mx-auto flex w-full max-w-4xl flex-col gap-3">
            <div
              onDrop={handleDrop}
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
              <span>拖拽文件到此处，或点击选择文件</span>
              <span className="text-xs">支持 PDF/Word/Excel/PPT/文本/代码/数据 等格式, 可多选</span>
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
                  <span>已选择文件</span>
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
      )}

      {/* ── 步骤2: 分段与清洗 + 预览 ── */}
      {step === 2 && (
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:overflow-hidden md:px-6">
          <div className="mx-auto grid w-full max-w-4xl grid-cols-1 gap-4 md:h-full md:min-h-0 md:grid-cols-2 md:grid-rows-1">
            {/* 左: 配置(独立滚动) */}
            <div className="flex min-h-0 flex-col gap-3 md:overflow-y-auto md:pr-1">
              <SectionCard icon={<Layers className="h-4 w-4" />} title="分段设置">
                <div className="flex flex-col gap-2">
                  <Label>分段模式</Label>
                  <SegmentedControl
                    options={CHUNK_MODE_OPTIONS}
                    value={chunkMode}
                    onChange={setChunkMode}
                    ariaLabel="分段模式"
                  />
                  {chunkMode === 'parent_child' && (
                    <>
                      <SegmentedControl
                        options={[
                          { value: 'paragraph', label: '段落模式' },
                          { value: 'fulltext', label: '全文模式' },
                        ]}
                        value={parentChildMode}
                        onChange={setParentChildMode}
                        ariaLabel="父子分段模式"
                      />
                      {parentChildMode === 'fulltext' && (
                        <p className="text-xs text-muted-foreground">
                          整篇文档作为父块并直接检索, 超过 10000 tokens 自动截断。
                        </p>
                      )}
                    </>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="wizard-delimiter">分段标识符</Label>
                    <Input
                      id="wizard-delimiter"
                      value={delimiter}
                      maxLength={16}
                      onChange={(e) => setDelimiter(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="wizard-size">分段最大长度</Label>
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
                    <Label htmlFor="wizard-overlap">分段重叠长度</Label>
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
                    {previewLoading ? '生成中...' : '预览块'}
                  </Button>
                  <span className="text-xs text-muted-foreground">
                    按当前配置生成预览, 每页最多 {PREVIEW_PAGE_SIZE} 块
                  </span>
                </div>
              </SectionCard>

              <SectionCard
                icon={<Sparkles className="h-4 w-4" />}
                title="文本处理规则"
                description="导入时对文本做预处理, 可多选"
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
                        <span>{rule.label}</span>
                      </label>
                    )
                  })}
                </div>
              </SectionCard>

              <SectionCard icon={<Database className="h-4 w-4" />} title="索引方式">
                <SegmentedControl
                  options={
                    chunkMode === 'parent_child'
                      ? [{ value: 'high_quality' as const, label: '高质量' }]
                      : [
                          { value: 'high_quality' as const, label: '高质量' },
                          { value: 'economy' as const, label: '经济' },
                        ]
                  }
                  value={effectiveIndexMethod}
                  onChange={setIndexMethod}
                  ariaLabel="索引方式"
                />
                <p className="text-xs text-muted-foreground">
                  {effectiveIndexMethod === 'economy'
                    ? '每个数据块提取 10 个关键词建立索引, 不消耗 token, 精度略有降低。'
                    : '调用嵌入模型进行精确检索。'}
                </p>
                {effectiveIndexMethod === 'high_quality' && (
                  <div className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-3">
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="wizard-embed-base-url">Ollama 服务地址</Label>
                      <Input
                        id="wizard-embed-base-url"
                        value={embeddingBaseUrl}
                        placeholder="http://192.168.1.10:11434"
                        onChange={(e) => setEmbeddingBaseUrl(e.target.value)}
                      />
                      <p className="text-xs text-muted-foreground">
                        填写后可直连已有 Ollama 服务, 无需部署本地 ollama 镜像; 留空则使用全局嵌入服务。
                      </p>
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div className="flex flex-col gap-1.5">
                        <Label htmlFor="wizard-embed-model">嵌入模型</Label>
                        <Input
                          id="wizard-embed-model"
                          value={embeddingModel}
                          placeholder="留空=全局默认(bge-m3)"
                          onChange={(e) => setEmbeddingModel(e.target.value)}
                        />
                      </div>
                      <div className="flex flex-col gap-1.5">
                        <Label htmlFor="wizard-embed-dim">向量维度</Label>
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

              <SectionCard icon={<Search className="h-4 w-4" />} title="检索设置">
                {effectiveIndexMethod === 'economy' ? (
                  <p className="text-xs text-muted-foreground">
                    经济模式固定使用关键词检索。
                  </p>
                ) : (
                  <SegmentedControl
                    options={RETRIEVAL_OPTIONS}
                    value={retrievalMode}
                    onChange={setRetrievalMode}
                    ariaLabel="检索方式"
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
                      Score 阈值 ({threshold.toFixed(2)})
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
                  <Label htmlFor="wizard-rerank">Rerank 模型</Label>
                  <Input
                    id="wizard-rerank"
                    value={rerankModel}
                    placeholder="留空=不启用重排"
                    onChange={(e) => setRerankModel(e.target.value)}
                  />
                </div>
                {needsEmbedding && (
                  <span className="text-xs text-muted-foreground">
                    嵌入能力需部署 Ollama 并配置 EMBEDDING_PROVIDER。
                  </span>
                )}
              </SectionCard>
            </div>

            {/* 右: 预览(固定高度, 内部滚动 + 分页) */}
            <div className="flex min-h-0 flex-col overflow-hidden rounded-xl border bg-card md:h-full">
              <div className="flex shrink-0 items-center justify-between gap-2 border-b px-3 py-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Eye className="h-4 w-4 text-muted-foreground" />
                    预览块
                  </div>
                  <p className="truncate text-xs text-muted-foreground" title={previewFile?.filename}>
                    源文件: {previewFile?.filename ?? '-'}
                  </p>
                </div>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {previewLoading
                    ? '生成中...'
                    : previewChunks.length > 0
                      ? `共 ${previewTotal} 块`
                      : '未预览'}
                </span>
              </div>

              {previewStale && !previewLoading && (
                <p className="shrink-0 border-b bg-amber-500/10 px-3 py-1.5 text-[11px] text-amber-700 dark:text-amber-400">
                  配置已变更, 点击左侧「预览块」刷新预览
                </p>
              )}

              {previewChunks.length > 0 && (
                <div className="flex shrink-0 items-center justify-between gap-2 border-b bg-muted/30 px-3 py-1.5 text-xs text-muted-foreground">
                  <span>
                    第 {previewPage} / {previewPages} 页 · 每页 {PREVIEW_PAGE_SIZE} 块
                  </span>
                  <div className="flex items-center gap-1">
                    <Button
                      size="icon-xs"
                      variant="outline"
                      className="cursor-pointer"
                      title="上一页"
                      disabled={previewPage <= 1}
                      onClick={() => setPreviewPage((p) => Math.max(1, p - 1))}
                    >
                      <ChevronLeft />
                    </Button>
                    <Button
                      size="icon-xs"
                      variant="outline"
                      className="cursor-pointer"
                      title="下一页"
                      disabled={previewPage >= previewPages}
                      onClick={() => setPreviewPage((p) => Math.min(previewPages, p + 1))}
                    >
                      <ChevronRight />
                    </Button>
                  </div>
                </div>
              )}

              <div className="h-[320px] overflow-y-auto p-2 md:h-auto md:min-h-0 md:flex-1">
                {previewError ? (
                  <p className="p-2 text-xs text-destructive">{previewError}</p>
                ) : previewLoading ? (
                  <p className="p-2 text-xs text-muted-foreground">正在生成预览...</p>
                ) : previewChunks.length === 0 ? (
                  <div className="flex h-full flex-col items-center justify-center gap-1 px-4 text-center text-xs text-muted-foreground">
                    <Eye className="h-6 w-6 opacity-40" />
                    <p>点击左侧「预览块」按当前分段配置生成预览</p>
                  </div>
                ) : (
                  previewPageChunks.map((chunk) => (
                    <div key={chunk.seq} className="mb-2 rounded-lg border bg-background p-2">
                      <div className="mb-1 flex items-center gap-2 text-[11px] text-muted-foreground">
                        <Badge variant="secondary" className="text-[10px]">
                          #{chunk.seq + 1}
                        </Badge>
                        <span>{chunk.char_count} 字符</span>
                      </div>
                      <p className="whitespace-pre-wrap break-words text-xs leading-relaxed">
                        {chunk.content}
                      </p>
                      {chunk.parent_content && chunk.parent_content !== chunk.content && (
                        <details className="mt-1">
                          <summary className="cursor-pointer text-[11px] text-muted-foreground">
                            查看父块
                          </summary>
                          <p className="mt-1 whitespace-pre-wrap break-words rounded bg-muted p-2 text-xs">
                            {chunk.parent_content}
                          </p>
                        </details>
                      )}
                      {chunk.keywords && chunk.keywords.length > 0 && (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {chunk.keywords.map((kw) => (
                            <Badge key={kw} variant="outline" className="text-[10px]">
                              {kw}
                            </Badge>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>

              {previewTruncated && (
                <p className="shrink-0 border-t px-3 py-1.5 text-[11px] text-muted-foreground">
                  共 {previewTotal} 块, 仅展示前 {PREVIEW_FETCH_LIMIT} 块
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── 步骤3: 处理并完成 ── */}
      {step === 3 && (
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
          <div className="mx-auto flex w-full max-w-4xl flex-col gap-4">
            <section className="rounded-xl border bg-card p-4">
              <h3 className="mb-3 text-sm font-medium">知识库信息</h3>
              <div className="flex flex-col gap-3">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="wizard-name">知识库名称</Label>
                  <Input
                    id="wizard-name"
                    value={name}
                    maxLength={50}
                    autoFocus
                    placeholder="给知识库起个名字"
                    onChange={(e) => setName(e.target.value)}
                    disabled={processing || !!createdKbId}
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <Label>头像图标</Label>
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
                  <Label htmlFor="wizard-desc">描述(可选)</Label>
                  <Textarea
                    id="wizard-desc"
                    value={description}
                    maxLength={500}
                    rows={2}
                    placeholder="简要描述该库用途, 便于Agent规划阶段识别何时检索"
                    onChange={(e) => setDescription(e.target.value)}
                    disabled={processing || !!createdKbId}
                  />
                </div>
              </div>
            </section>

            {/* 配置摘要 */}
            <section className="rounded-xl border bg-card p-4">
              <h3 className="mb-3 text-sm font-medium">配置摘要</h3>
              <div className="flex flex-wrap gap-1 text-xs text-muted-foreground">
                <Badge variant="outline">
                  {chunkMode === 'parent_child' ? '父子分段' : '通用分段'}
                  {chunkMode === 'parent_child' && (parentChildMode === 'fulltext' ? ' · 全文' : ' · 段落')}
                </Badge>
                <Badge variant="outline">
                  {effectiveIndexMethod === 'economy' ? '经济模式' : '高质量模式'}
                </Badge>
                <Badge variant="outline">
                  {effectiveRetrievalMode === 'vector'
                    ? '向量检索'
                    : effectiveRetrievalMode === 'fulltext'
                      ? '全文检索'
                      : effectiveRetrievalMode === 'keyword'
                        ? '关键词检索'
                        : '混合检索'}
                </Badge>
                <Badge variant="outline">Top K {topK}</Badge>
                <Badge variant="outline">阈值 {threshold.toFixed(2)}</Badge>
                <Badge variant="outline">{files.length} 个文件</Badge>
              </div>
            </section>

            {/* 处理进度 */}
            {progress.length > 0 && (
              <section className="overflow-hidden rounded-xl border bg-card">
                <div className="border-b px-4 py-2.5 text-sm font-medium">
                  处理进度 {succeededCount}/{progress.length}
                  {failedCount > 0 && (
                    <span className="ml-2 text-xs text-destructive">失败 {failedCount}</span>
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
                        <span className="text-xs text-muted-foreground">等待中</span>
                      )}
                      {item.status === 'uploading' && (
                        <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                      )}
                      {item.status === 'success' && (
                        <span className="text-xs text-green-600">已完成</span>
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
                处理完成, 点击「完成」返回知识库详情。
              </p>
            )}
          </div>
        </div>
      )}

      {/* 底部操作(常驻, 不随内容滚动) */}
      <div className="shrink-0 border-t bg-background px-4 py-3 md:px-6">
        <div className="mx-auto flex w-full max-w-4xl justify-end gap-2">
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => {
              if (step === 1) onCancel()
              else setStep((prev) => (prev - 1) as Step)
            }}
            disabled={processing}
          >
            {step === 1 ? '取消' : '上一步'}
          </Button>

          {step === 1 && (
            <Button
              className="cursor-pointer"
              disabled={files.length === 0}
              onClick={() => setStep(2)}
            >
              下一步
            </Button>
          )}
          {step === 2 && (
            <Button className="cursor-pointer" onClick={() => setStep(3)}>
              下一步
            </Button>
          )}
          {step === 3 && !allDone && (
            <Button
              className="cursor-pointer"
              onClick={() => void handleProcess()}
              disabled={processing || !name.trim() || files.length === 0}
            >
              {processing ? (
                <>
                  <Loader2 className="mr-1 h-4 w-4 animate-spin" />
                  处理中...
                </>
              ) : (
                '开始处理'
              )}
            </Button>
          )}
          {step === 3 && allDone && (
            <Button className="cursor-pointer" onClick={() => void handleFinish()}>
              完成
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
