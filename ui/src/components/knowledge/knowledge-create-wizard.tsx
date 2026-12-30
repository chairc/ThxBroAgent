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

import { useCallback, useRef, useState } from 'react'
import { Loader2, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n/provider'
import { knowledgeApi } from '@/lib/api/knowledge'
import {
  BINARY_EXTENSIONS,
  TEXT_EXTENSION_GROUPS,
} from './document-import-dialog'
import {
  ICON_OPTIONS,
  KnowledgeWizardChunkStep,
  KnowledgeWizardFilesStep,
  KnowledgeWizardFinishStep,
  decodeDelimiter,
  useKnowledgeChunkConfig,
  useKnowledgeChunkPreview,
  type WizardFileItem,
  type WizardProgressItem,
  type WizardStep,
} from './knowledge-wizard-steps'

/** 二进制文件大小上限(对齐服务端 binary_extractors.MAX_RAW_BYTES) */
const MAX_BINARY_BYTES = 10 * 1024 * 1024

const TEXT_EXTENSIONS = Object.values(TEXT_EXTENSION_GROUPS).flat()

type KnowledgeCreateWizardProps = Readonly<{
  /** 创建并处理完成后回调(父组件刷新列表并选中) */
  onCreated: (kbId: string) => void | Promise<void>
  /** 取消创建, 返回知识库详情 */
  onCancel: () => void
}>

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
  const { t } = useI18n()
  const [step, setStep] = useState<WizardStep>(1)

  // 步骤1: 文件
  const [files, setFiles] = useState<WizardFileItem[]>([])
  const [dragOver, setDragOver] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // 步骤2: 分段与清洗 (配置状态与分块预览由独立控制器管理)
  const chunkConfig = useKnowledgeChunkConfig()
  // 预览源文件: 第一个成功读取的文件
  const previewFile = files[0]
  const preview = useKnowledgeChunkPreview({ previewFile, config: chunkConfig })

  // 步骤3: 处理与命名
  const [name, setName] = useState('')
  const [icon, setIcon] = useState(ICON_OPTIONS[0])
  const [description, setDescription] = useState('')
  const [processing, setProcessing] = useState(false)
  const [progress, setProgress] = useState<WizardProgressItem[]>([])
  const [createdKbId, setCreatedKbId] = useState<string | null>(null)
  const [errorText, setErrorText] = useState('')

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
    const accepted: WizardFileItem[] = []
    const rejected: string[] = []

    for (const file of Array.from(fileList)) {
      const lower = file.name.toLowerCase()
      const isText = TEXT_EXTENSIONS.some((ext) => lower.endsWith(ext))
      const isBinary = BINARY_EXTENSIONS.some((ext) => lower.endsWith(ext))
      if (!isText && !isBinary) {
        rejected.push(t('knowledge.wizard.rejected.unsupported', { name: file.name }))
        continue
      }
      if (isBinary && file.size > MAX_BINARY_BYTES) {
        rejected.push(
          t('knowledge.wizard.rejected.tooLarge', {
            name: file.name,
            limit: Math.floor(MAX_BINARY_BYTES / 1024 / 1024),
          }),
        )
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
        rejected.push(t('knowledge.wizard.rejected.readFailed', { name: file.name }))
      }
    }

    if (accepted.length > 0) {
      setFiles((prev) => [...prev, ...accepted])
    }
    if (rejected.length > 0) {
      setErrorText(t('knowledge.wizard.rejected.summary', { list: rejected.join(', ') }))
    } else {
      setErrorText('')
    }
  }, [t])

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      setDragOver(false)
      if (e.dataTransfer.files.length > 0) void addFiles(e.dataTransfer.files)
    },
    [addFiles],
  )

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
          chunk_mode: chunkConfig.chunkMode,
          parent_child_mode: chunkConfig.parentChildMode,
          chunk_delimiter: decodeDelimiter(chunkConfig.delimiter),
          preprocessing_rules: chunkConfig.preprocessRules,
          chunk_size: chunkConfig.chunkSize,
          chunk_overlap: chunkConfig.chunkOverlap,
          index_method: chunkConfig.effectiveIndexMethod,
          retrieval_mode: chunkConfig.effectiveRetrievalMode,
          embedding_base_url: chunkConfig.embeddingBaseUrl.trim(),
          embedding_model: chunkConfig.embeddingModel,
          embedding_dim: chunkConfig.embeddingDim,
          similarity_threshold: chunkConfig.threshold,
          top_k: chunkConfig.topK,
          rerank_model: chunkConfig.rerankModel,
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
                    error: error instanceof Error ? error.message : t('knowledge.wizard.import.failed'),
                  }
                : p
            )
          )
        }
      }
    } catch (error) {
      setErrorText(error instanceof Error ? error.message : t('knowledge.wizard.create.failed'))
    } finally {
      setProcessing(false)
    }
  }

  const handleFinish = async () => {
    if (createdKbId) await onCreated(createdKbId)
  }

  const allDone = progress.length > 0 && progress.every((p) => p.status === 'success' || p.status === 'error')

  const stepDescription =
    step === 1
      ? t('knowledge.wizard.step1')
      : step === 2
        ? t('knowledge.wizard.step2')
        : t('knowledge.wizard.step3')

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* 头部: 标题 + 步骤指示(固定) */}
      <div className="shrink-0 border-b px-4 py-4 md:px-6">
        <div className="mx-auto w-full max-w-4xl">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h1 className="text-lg font-semibold">{t('knowledge.common.newKnowledgeBase')}</h1>
              <p className="mt-0.5 text-sm text-muted-foreground">{stepDescription}</p>
            </div>
            <Button
              size="icon-sm"
              variant="ghost"
              className="cursor-pointer"
              title={t('knowledge.wizard.cancelTitle')}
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
      <KnowledgeWizardFilesStep
        step={step}
        files={files}
        dragOver={dragOver}
        setDragOver={setDragOver}
        fileInputRef={fileInputRef}
        onDrop={handleDrop}
        addFiles={addFiles}
        setFiles={setFiles}
        errorText={errorText}
      />

      {/* ── 步骤2: 分段与清洗 + 预览 ── */}
      <KnowledgeWizardChunkStep
        step={step}
        config={chunkConfig}
        preview={preview}
        previewFile={previewFile}
      />

      {/* ── 步骤3: 处理并完成 ── */}
      <KnowledgeWizardFinishStep
        step={step}
        config={chunkConfig}
        files={files}
        name={name}
        setName={setName}
        icon={icon}
        setIcon={setIcon}
        description={description}
        setDescription={setDescription}
        processing={processing}
        createdKbId={createdKbId}
        progress={progress}
        errorText={errorText}
        allDone={allDone}
      />

      {/* 底部操作(常驻, 不随内容滚动) */}
      <div className="shrink-0 border-t bg-background px-4 py-3 md:px-6">
        <div className="mx-auto flex w-full max-w-4xl justify-end gap-2">
          <Button
            variant="outline"
            className="cursor-pointer"
            onClick={() => {
              if (step === 1) onCancel()
              else setStep((prev) => (prev - 1) as WizardStep)
            }}
            disabled={processing}
          >
            {step === 1 ? t('common.cancel') : t('knowledge.wizard.action.prev')}
          </Button>

          {step === 1 && (
            <Button
              className="cursor-pointer"
              disabled={files.length === 0}
              onClick={() => setStep(2)}
            >
              {t('knowledge.wizard.action.next')}
            </Button>
          )}
          {step === 2 && (
            <Button className="cursor-pointer" onClick={() => setStep(3)}>
              {t('knowledge.wizard.action.next')}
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
                  {t('knowledge.common.processing')}
                </>
              ) : (
                t('knowledge.wizard.action.start')
              )}
            </Button>
          )}
          {step === 3 && allDone && (
            <Button className="cursor-pointer" onClick={() => void handleFinish()}>
              {t('knowledge.wizard.action.finish')}
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
