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
import { useI18n } from '@/i18n/provider'
import type { KnowledgeBase } from '@/lib/api/types'

/** 检索模式选项 */
const RETRIEVAL_MODES = [
  {
    value: 'keyword',
    labelKey: 'knowledge.form.mode.keyword.label',
    descKey: 'knowledge.form.mode.keyword.desc',
  },
  {
    value: 'vector',
    labelKey: 'knowledge.form.mode.vector.label',
    descKey: 'knowledge.form.mode.vector.desc',
  },
  {
    value: 'hybrid',
    labelKey: 'knowledge.form.mode.hybrid.label',
    descKey: 'knowledge.form.mode.hybrid.desc',
  },
  {
    value: 'fulltext',
    labelKey: 'knowledge.form.mode.fulltext.label',
    descKey: 'knowledge.form.mode.fulltext.desc',
  },
] as const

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
  const { t } = useI18n()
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
  const selectedMode = retrievalOptions.find((m) => m.value === retrievalMode)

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
              <h1 className="truncate text-lg font-semibold">{t('knowledge.form.title')}</h1>
              <p className="text-sm text-muted-foreground">
                {t('knowledge.form.subtitle', { name: editing.name })}
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* 表单内容(独立滚动) */}
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6">
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-4">
          <SettingsSection
            icon={<Database className="h-4 w-4" />}
            title={t('knowledge.form.section.basic')}
          >
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="kb-name">{t('knowledge.common.knowledgeBaseName')}</Label>
              <Input
                id="kb-name"
                value={name}
                maxLength={50}
                autoFocus
                placeholder={t('knowledge.form.placeholder.name')}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="kb-icon">{t('knowledge.form.label.icon')}</Label>
              <Input
                id="kb-icon"
                value={icon}
                maxLength={8}
                placeholder={t('knowledge.form.placeholder.icon')}
                onChange={(e) => setIcon(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="kb-description">{t('knowledge.form.label.description')}</Label>
              <Textarea
                id="kb-description"
                value={description}
                maxLength={500}
                rows={2}
                placeholder={t('knowledge.form.placeholder.description')}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </SettingsSection>

          <SettingsSection
            icon={<Search className="h-4 w-4" />}
            title={t('knowledge.form.section.retrieval')}
            description={isEconomy ? t('knowledge.form.retrieval.economyHint') : undefined}
          >
            <div className="flex flex-col gap-1.5">
              <Label>{t('knowledge.form.label.retrievalMode')}</Label>
              <Select value={retrievalMode} onValueChange={setRetrievalMode}>
                <SelectTrigger className="w-full">
                  <SelectValue
                    placeholder={
                      selectedMode
                        ? t(selectedMode.labelKey)
                        : t('knowledge.form.placeholder.select')
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {retrievalOptions.map((mode) => (
                    <SelectItem key={mode.value} value={mode.value}>
                      <div className="flex flex-col gap-0.5">
                        <span>{t(mode.labelKey)}</span>
                        <span className="text-xs text-muted-foreground">{t(mode.descKey)}</span>
                      </div>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {needsEmbedding && (
              <div className="flex flex-col gap-3 rounded-lg border bg-muted/30 p-3">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="embedding-base-url">{t('knowledge.common.ollamaBaseUrl')}</Label>
                  <Input
                    id="embedding-base-url"
                    value={embeddingBaseUrl}
                    placeholder="http://192.168.1.10:11434"
                    onChange={(e) => setEmbeddingBaseUrl(e.target.value)}
                  />
                  <span className="text-xs text-muted-foreground">
                    {t('knowledge.form.embedding.baseUrlHint')}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="embedding-model">{t('knowledge.common.embeddingModel')}</Label>
                    <Input
                      id="embedding-model"
                      value={embeddingModel}
                      placeholder={t('knowledge.form.embedding.modelPlaceholder')}
                      onChange={(e) => setEmbeddingModel(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="embedding-dim">{t('knowledge.common.embeddingDim')}</Label>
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
                    {t('knowledge.form.label.threshold', {
                      value: similarityThreshold.toFixed(2),
                    })}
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
                      ? t('knowledge.form.threshold.range', {
                          value: similarityThreshold.toFixed(2),
                        })
                      : t('knowledge.form.threshold.disabled')}
                  </span>
                </div>
              </div>
            )}
          </SettingsSection>

          <SettingsSection
            icon={<Layers className="h-4 w-4" />}
            title={t('knowledge.form.section.chunk')}
          >
            <div className="grid grid-cols-2 gap-3">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="chunk-size">{t('knowledge.form.label.chunkSize')}</Label>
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
                <Label htmlFor="chunk-overlap">{t('knowledge.form.label.chunkOverlap')}</Label>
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
              {t('knowledge.form.chunkHint')}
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
            {t('common.cancel')}
          </Button>
          <Button
            className="cursor-pointer"
            onClick={() => void handleSubmit()}
            disabled={submitting || !name.trim()}
          >
            {submitting ? t('knowledge.common.processing') : t('common.save')}
          </Button>
        </div>
      </div>
    </div>
  )
}
