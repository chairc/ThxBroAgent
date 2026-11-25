'use client'

import { useState } from 'react'
import { Database, Layers, Search, Settings2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { KnowledgeBase } from '@/lib/api/types'

/** 检索模式选项 */
const RETRIEVAL_MODES = [
  { value: 'keyword', label: '关键词(FTS)', desc: 'CJK bigram 分词 + PostgreSQL FTS 关键词匹配' },
  { value: 'vector', label: '向量语义', desc: '嵌入模型生成向量 + 余弦相似度语义检索' },
  { value: 'hybrid', label: '混合(Hybrid)', desc: 'FTS关键词 + 向量语义 + RRF融合排序(推荐)' },
  { value: 'fulltext', label: '全文检索', desc: '纯PG FTS全文检索(不加CJK分词,适合英文)' },
]

interface KnowledgeFormData {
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

type KnowledgeSettingsFormProps = Readonly<{
  /** 编辑目标知识库 */
  editing: KnowledgeBase
  /** 提交回调(返回false表示失败, 面板保持打开) */
  onSubmit: (data: KnowledgeFormData) => Promise<boolean>
  /** 取消编辑 */
  onCancel: () => void
}>

/** 配置分组卡片 */
function SettingsSection({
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
 * 知识库设置面板(右侧内嵌, 非弹窗)
 *
 * 用于编辑已有知识库的名称/描述/检索与分块配置;
 * 新建走三步向导(KnowledgeCreateWizard)。
 */
export function KnowledgeSettingsForm({
  editing,
  onSubmit,
  onCancel,
}: KnowledgeSettingsFormProps) {
  const [name, setName] = useState(editing.name ?? '')
  const [description, setDescription] = useState(editing.description ?? '')
  const [icon, setIcon] = useState(editing.icon ?? '')
  const [retrievalMode, setRetrievalMode] = useState(editing.retrieval_mode ?? 'hybrid')
  const [embeddingBaseUrl, setEmbeddingBaseUrl] = useState(editing.embedding_base_url ?? '')
  const [embeddingModel, setEmbeddingModel] = useState(editing.embedding_model ?? '')
  const [embeddingDim, setEmbeddingDim] = useState(editing.embedding_dim ?? 768)
  const [similarityThreshold, setSimilarityThreshold] = useState(editing.similarity_threshold ?? 0.5)
  const [chunkSize, setChunkSize] = useState(editing.chunk_size ?? 1024)
  const [chunkOverlap, setChunkOverlap] = useState(editing.chunk_overlap ?? 50)
  const [submitting, setSubmitting] = useState(false)

  const needsEmbedding = retrievalMode === 'vector' || retrievalMode === 'hybrid'
  // 经济模式固定关键词检索; 高质量模式仅支持向量/全文/混合(Dify规则)。
  // 直接列出keyword会让高质量库选中后被后端静默改回hybrid, 造成"选了没生效"。
  const isEconomy = editing.index_method === 'economy'
  const retrievalOptions = isEconomy
    ? RETRIEVAL_MODES.filter((m) => m.value === 'keyword')
    : RETRIEVAL_MODES.filter((m) => m.value !== 'keyword')

  const handleSubmit = async () => {
    const trimmed = name.trim()
    if (!trimmed || submitting) return
    // 数字输入框清空/非法输入会得到0或NaN, 提交前夹紧到后端合法区间
    // (否则后端校验422, 用户只能看到笼统的失败提示)
    const safeDim = Math.min(4096, Math.max(64, Math.round(embeddingDim) || 768))
    const safeChunkSize = Math.min(4000, Math.max(100, Math.round(chunkSize) || 1024))
    const safeOverlap = Math.min(500, Math.max(0, Math.round(chunkOverlap) || 0))
    setSubmitting(true)
    try {
      await onSubmit({
        name: trimmed,
        description: description.trim(),
        icon: icon.trim(),
        retrieval_mode: retrievalMode,
        embedding_base_url: embeddingBaseUrl.trim(),
        embedding_model: embeddingModel,
        embedding_dim: safeDim,
        similarity_threshold: similarityThreshold,
        chunk_size: safeChunkSize,
        chunk_overlap: safeOverlap,
      })
    } finally {
      // onSubmit异常时也必须复位, 避免按钮永久停留在"处理中..."
      setSubmitting(false)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* 头部(固定) */}
      <div className="shrink-0 border-b px-4 py-4 md:px-6">
        <div className="mx-auto w-full max-w-3xl">
          <div className="flex items-center gap-2">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <Settings2 className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <h1 className="truncate text-lg font-semibold">知识库设置</h1>
              <p className="text-sm text-muted-foreground">
                编辑「{editing.name}」的基本信息、检索与分块配置
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* 表单内容(独立滚动) */}
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-4">
          <SettingsSection icon={<Database className="h-4 w-4" />} title="基本信息">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="kb-name">知识库名称</Label>
              <Input
                id="kb-name"
                value={name}
                maxLength={50}
                autoFocus
                placeholder="请输入知识库名称"
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="kb-icon">头像图标(可选, 支持 emoji)</Label>
              <Input
                id="kb-icon"
                value={icon}
                maxLength={8}
                placeholder="如 📘"
                onChange={(e) => setIcon(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="kb-description">描述(可选)</Label>
              <Textarea
                id="kb-description"
                value={description}
                maxLength={500}
                rows={2}
                placeholder="简要描述该库的用途, 便于Agent规划阶段识别何时检索"
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </SettingsSection>

          <SettingsSection
            icon={<Search className="h-4 w-4" />}
            title="检索配置"
            description={isEconomy ? '经济模式在创建时已确定, 固定使用关键词检索' : undefined}
          >
            <div className="flex flex-col gap-1.5">
              <Label>检索模式</Label>
              <Select value={retrievalMode} onValueChange={setRetrievalMode}>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder={retrievalOptions.find(m => m.value === retrievalMode)?.label || '请选择'} />
                </SelectTrigger>
                <SelectContent>
                  {retrievalOptions.map((mode) => (
                    <SelectItem key={mode.value} value={mode.value}>
                      <div className="flex flex-col gap-0.5">
                        <span>{mode.label}</span>
                        <span className="text-xs text-muted-foreground">{mode.desc}</span>
                      </div>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {needsEmbedding && (
              <div className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-3">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="embedding-base-url">Ollama 服务地址</Label>
                  <Input
                    id="embedding-base-url"
                    value={embeddingBaseUrl}
                    placeholder="http://192.168.1.10:11434"
                    onChange={(e) => setEmbeddingBaseUrl(e.target.value)}
                  />
                  <span className="text-xs text-muted-foreground">
                    填写后直连该地址的 Ollama 服务(无需本地镜像); 留空使用全局嵌入服务
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="embedding-model">嵌入模型</Label>
                    <Input
                      id="embedding-model"
                      value={embeddingModel}
                      placeholder="留空=使用全局默认(bge-m3)"
                      onChange={(e) => setEmbeddingModel(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="embedding-dim">向量维度</Label>
                    <Input
                      id="embedding-dim"
                      type="number"
                      min={64}
                      max={4096}
                      value={embeddingDim}
                      onChange={(e) => setEmbeddingDim(Number(e.target.value))}
                    />
                  </div>
                </div>
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="similarity-threshold">
                    相似度阈值 ({similarityThreshold.toFixed(2)})
                  </Label>
                  <Input
                    id="similarity-threshold"
                    type="range"
                    min={0}
                    max={100}
                    value={Math.round(similarityThreshold * 100)}
                    onChange={(e) => setSimilarityThreshold(Number(e.target.value) / 100)}
                    className="cursor-pointer"
                  />
                  <span className="text-xs text-muted-foreground">
                    {similarityThreshold > 0
                      ? `仅返回相似度 ≥ ${similarityThreshold.toFixed(2)} 的结果`
                      : '0 = 不启用阈值过滤'}
                  </span>
                </div>
              </div>
            )}
          </SettingsSection>

          <SettingsSection icon={<Layers className="h-4 w-4" />} title="分块配置">
            <div className="grid grid-cols-2 gap-3">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="chunk-size">分块大小(字符)</Label>
                <Input
                  id="chunk-size"
                  type="number"
                  min={100}
                  max={4000}
                  step={100}
                  value={chunkSize}
                  onChange={(e) => setChunkSize(Number(e.target.value))}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="chunk-overlap">分块重叠(字符)</Label>
                <Input
                  id="chunk-overlap"
                  type="number"
                  min={0}
                  max={500}
                  step={50}
                  value={chunkOverlap}
                  onChange={(e) => setChunkOverlap(Number(e.target.value))}
                />
              </div>
            </div>
            <p className="text-xs text-muted-foreground">
              分块参数仅影响后续导入的文档, 已导入文档需重新导入后生效。
            </p>
          </SettingsSection>
        </div>
      </div>

      {/* 底部操作(常驻) */}
      <div className="shrink-0 border-t bg-background px-4 py-3 md:px-6">
        <div className="mx-auto flex w-full max-w-3xl justify-end gap-2">
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={onCancel}
            disabled={submitting}
          >
            取消
          </Button>
          <Button
            className="cursor-pointer"
            onClick={() => void handleSubmit()}
            disabled={submitting || !name.trim()}
          >
            {submitting ? '处理中...' : '保存'}
          </Button>
        </div>
      </div>
    </div>
  )
}
