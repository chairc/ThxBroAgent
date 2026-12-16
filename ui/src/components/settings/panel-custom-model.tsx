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
 * 设置面板: 自定义模型
 *
 * 管理当前用户自带密钥的模型(个人模型): 卡片列表 + 右侧抽屉编辑。
 * 平台官方模型在面板内可展开查看(只读), 顶部给出数量提示;
 * 模型目录功能未开放时(后端 404)展示加载失败态, 不影响其他设置项。
 */
import { useCallback, useEffect, useState } from 'react'
import { deferTask } from '@/lib/ui/defer'
import type { CSSProperties } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Loader2,
  Pencil,
  Plus,
  Star,
  Trash2,
  XCircle,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { SegmentedControl } from '@/components/ui/segmented-control'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
} from '@/components/ui/select'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Switch } from '@/components/ui/switch'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { useModelFavorites } from '@/hooks/use-model-favorites'
import type { MessageKey } from '@/i18n/types'
import { cn } from '@/lib/utils'
import { modelApi } from '@/lib/api'
import { notifyModelCatalogChanged } from '@/lib/chat/model-selection'
import type {
  ChatModelOption,
  ModelParams,
  ModelProbeResult,
  ModelProviderKind,
  PersonalLLMModel,
  PersonalLLMModelPayload,
} from '@/lib/api/types'

/** 各协议的默认接入地址(切换协议且地址为空/仍为预设时自动填充) */
const PROVIDER_PRESETS: Record<ModelProviderKind, string> = {
  openai: 'https://api.openai.com/v1',
  anthropic: 'https://api.anthropic.com/v1',
  gemini: 'https://generativelanguage.googleapis.com/v1beta',
}

const PROVIDERS: readonly ModelProviderKind[] = ['openai', 'anthropic', 'gemini']

const DEFAULT_CONTEXT_WINDOW = 64000
const DEFAULT_MAX_OUTPUT_TOKENS = 8192

/** 视觉能力三态的可选值 */
type VisionState = 'auto' | 'true' | 'false'

/** 编辑抽屉表单(数字与参数用字符串承载, 便于留空表示"用默认值") */
type ModelForm = {
  display_name: string
  provider: ModelProviderKind
  base_url: string
  model_name: string
  api_key: string
  context_window: string
  max_output_tokens: string
  supports_vision: VisionState
  supports_tools: boolean
  supports_thinking: boolean
  enabled: boolean
  temperature: string
  thinking_mode: 'enabled' | 'disabled' | 'off'
  reasoning_effort: 'low' | 'medium' | 'high' | 'max' | 'xhigh'
  max_retries: string
  timeout_seconds: string
  max_concurrency: string
}

const EMPTY_FORM: ModelForm = {
  display_name: '',
  provider: 'openai',
  base_url: '',
  model_name: '',
  api_key: '',
  context_window: String(DEFAULT_CONTEXT_WINDOW),
  max_output_tokens: String(DEFAULT_MAX_OUTPUT_TOKENS),
  supports_vision: 'auto',
  supports_tools: true,
  supports_thinking: true,
  enabled: true,
  temperature: '',
  thinking_mode: 'enabled',
  reasoning_effort: 'high',
  max_retries: '',
  timeout_seconds: '',
  max_concurrency: '',
}

/**
 * 由已有模型回填表单
 *
 * Args:
 *   model: 个人模型
 *
 * Returns:
 *   编辑抽屉初始表单
 */
function formFromModel(model: PersonalLLMModel): ModelForm {
  const params = model.params ?? {}
  const vision: VisionState =
    model.supports_vision === 'auto' ? 'auto' : model.supports_vision ? 'true' : 'false'
  const asText = (value: unknown) => (value === undefined || value === null ? '' : String(value))
  return {
    display_name: model.display_name,
    provider: (model.provider as ModelProviderKind) ?? 'openai',
    base_url: model.base_url,
    model_name: model.model_name,
    api_key: '',
    context_window: String(model.context_window),
    max_output_tokens: String(model.max_output_tokens),
    supports_vision: vision,
    supports_tools: model.supports_tools,
    supports_thinking: model.supports_thinking,
    enabled: model.enabled,
    temperature: asText(params.temperature),
    thinking_mode: (params.thinking_mode as ModelForm['thinking_mode']) ?? 'enabled',
    reasoning_effort: (params.reasoning_effort as ModelForm['reasoning_effort']) ?? 'high',
    max_retries: asText(params.max_retries),
    timeout_seconds: asText(params.timeout_seconds),
    max_concurrency: asText(params.max_concurrency),
  }
}

/**
 * 表单转接口请求体
 *
 * Args:
 *   form: 编辑抽屉表单
 *   editing: 正在编辑的模型(新建时为 null)
 *
 * Returns:
 *   个人模型请求体
 */
function toPayload(form: ModelForm, editing: PersonalLLMModel | null): PersonalLLMModelPayload {
  const params: ModelParams = {
    thinking_mode: form.thinking_mode,
    reasoning_effort: form.reasoning_effort,
  }
  const numberParam = (raw: string): number | undefined => {
    const value = raw.trim()
    if (!value) return undefined
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : undefined
  }
  const temperature = numberParam(form.temperature)
  if (temperature !== undefined) params.temperature = temperature
  const maxRetries = numberParam(form.max_retries)
  if (maxRetries !== undefined) params.max_retries = maxRetries
  const timeout = numberParam(form.timeout_seconds)
  if (timeout !== undefined) params.timeout_seconds = timeout
  const concurrency = numberParam(form.max_concurrency)
  if (concurrency !== undefined) params.max_concurrency = concurrency

  const apiKey = form.api_key.trim()
  return {
    display_name: form.display_name.trim(),
    provider: form.provider,
    base_url: form.base_url.trim(),
    model_name: form.model_name.trim(),
    ...(apiKey ? { api_key: apiKey } : {}),
    context_window: Number(form.context_window) || DEFAULT_CONTEXT_WINDOW,
    max_output_tokens: Number(form.max_output_tokens) || 0,
    supports_vision: form.supports_vision === 'auto' ? 'auto' : form.supports_vision === 'true',
    supports_tools: form.supports_tools,
    supports_thinking: form.supports_thinking,
    enabled: form.enabled,
    is_default: editing?.is_default ?? false,
    params,
  }
}

/**
 * 校验表单必填项
 *
 * Args:
 *   form: 编辑抽屉表单
 *   editing: 正在编辑的模型(新建时为 null)
 *
 * Returns:
 *   首个错误的文案键; 校验通过返回 null
 */
function validateForm(form: ModelForm, editing: PersonalLLMModel | null): MessageKey | null {
  if (!form.display_name.trim()) return 'settings.customModel.error.nameRequired'
  if (!form.base_url.trim()) return 'settings.customModel.error.baseUrlRequired'
  if (!form.model_name.trim()) return 'settings.customModel.error.modelNameRequired'
  // 更新时留空表示保持原密钥, 新建时必须填写
  if (!editing && !form.api_key.trim()) return 'settings.customModel.error.apiKeyRequired'
  return null
}

export function PanelCustomModel() {
  const { t, locale } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { favoriteSet, toggleFavorite } = useModelFavorites()
  const [models, setModels] = useState<PersonalLLMModel[]>([])
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [officialModels, setOfficialModels] = useState<ChatModelOption[]>([])
  const [officialOpen, setOfficialOpen] = useState(false)
  const [editorOpen, setEditorOpen] = useState(false)
  const [editing, setEditing] = useState<PersonalLLMModel | null>(null)
  const [form, setForm] = useState<ModelForm>(EMPTY_FORM)
  const [formError, setFormError] = useState<MessageKey | null>(null)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [probe, setProbe] = useState<ModelProbeResult | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<PersonalLLMModel | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [pendingId, setPendingId] = useState<string | null>(null)

  const load = useCallback(async () => {
    setState('loading')
    try {
      const [mine, catalog] = await Promise.all([
        modelApi.listMyModels(),
        modelApi.listChatModels(),
      ])
      setModels(mine.models ?? [])
      setOfficialModels(catalog.official ?? [])
      setState('ready')
    } catch {
      setState('error')
    }
  }, [])

  useEffect(() => {
    deferTask(load)
  }, [load])

  const patchForm = (patch: Partial<ModelForm>) => {
    setForm((current) => ({ ...current, ...patch }))
    setProbe(null)
  }

  /** 切换协议: 地址为空或仍是其他协议预设时才自动填充, 避免覆盖用户自定义地址 */
  const handleProviderChange = (provider: ModelProviderKind) => {
    const currentBase = form.base_url.trim()
    const isPreset = Object.values(PROVIDER_PRESETS).includes(currentBase)
    patchForm({
      provider,
      ...(!currentBase || isPreset ? { base_url: PROVIDER_PRESETS[provider] } : {}),
    })
  }

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY_FORM)
    setFormError(null)
    setProbe(null)
    setEditorOpen(true)
  }

  const openEdit = (model: PersonalLLMModel) => {
    setEditing(model)
    setForm(formFromModel(model))
    setFormError(null)
    setProbe(null)
    setEditorOpen(true)
  }

  const handleSave = async () => {
    const error = validateForm(form, editing)
    if (error) {
      setFormError(error)
      return
    }
    setFormError(null)
    setSaving(true)
    try {
      const payload = toPayload(form, editing)
      if (editing) {
        await modelApi.updateMyModel(editing.id, payload)
      } else {
        await modelApi.createMyModel(payload)
      }
      setEditorOpen(false)
      // 通知聊天选择器立即刷新, 无需用户手动刷新页面
      notifyModelCatalogChanged()
      toast.success(
        t(editing ? 'settings.customModel.saveUpdated' : 'settings.customModel.saveCreated'),
      )
      await load()
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t('settings.customModel.error.saveFailed'),
      )
    } finally {
      setSaving(false)
    }
  }

  /** 探活使用当前表单值(不落库); 编辑已有模型时可复用库中密钥 */
  const handleTest = async () => {
    if (!form.base_url.trim()) {
      setFormError('settings.customModel.error.baseUrlRequired')
      return
    }
    if (!form.model_name.trim()) {
      setFormError('settings.customModel.error.modelNameRequired')
      return
    }
    if (!form.api_key.trim() && !editing) {
      toast.error(t('settings.customModel.test.apiKeyRequired'))
      return
    }
    setFormError(null)
    setTesting(true)
    setProbe(null)
    try {
      const apiKey = form.api_key.trim()
      const result = await modelApi.testMyModel({
        provider: form.provider,
        base_url: form.base_url.trim(),
        model_name: form.model_name.trim(),
        ...(apiKey ? { api_key: apiKey } : {}),
        ...(editing ? { model_id: editing.id } : {}),
        context_window: Number(form.context_window) || DEFAULT_CONTEXT_WINDOW,
        max_output_tokens: Number(form.max_output_tokens) || 0,
        supports_vision: form.supports_vision === 'auto' ? 'auto' : form.supports_vision === 'true',
        supports_tools: form.supports_tools,
        supports_thinking: form.supports_thinking,
        params: toPayload(form, editing).params,
      })
      setProbe(result)
      if (result.success) {
        toast.success(t('settings.customModel.test.success', { latency: result.latency_ms }))
      } else {
        toast.error(result.message || t('settings.customModel.test.failed'))
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : t('settings.customModel.test.failed')
      setProbe({ success: false, message, latency_ms: 0 })
      toast.error(message)
    } finally {
      setTesting(false)
    }
  }

  const handleToggleEnabled = async (model: PersonalLLMModel, enabled: boolean) => {
    setPendingId(model.id)
    try {
      await modelApi.setMyModelEnabled(model.id, enabled)
      notifyModelCatalogChanged()
      await load()
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t('settings.customModel.error.actionFailed'),
      )
    } finally {
      setPendingId(null)
    }
  }

  const handleSetDefault = async (model: PersonalLLMModel) => {
    setPendingId(model.id)
    try {
      await modelApi.setMyModelDefault(model.id)
      notifyModelCatalogChanged()
      await load()
      toast.success(t('settings.customModel.defaultSet'))
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t('settings.customModel.error.actionFailed'),
      )
    } finally {
      setPendingId(null)
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await modelApi.deleteMyModel(deleteTarget.id)
      setDeleteTarget(null)
      notifyModelCatalogChanged()
      await load()
      toast.success(t('settings.customModel.deleteDone'))
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : t('settings.customModel.error.actionFailed'),
      )
    } finally {
      setDeleting(false)
    }
  }

  /** 在本面板内展开/收起官方模型只读列表 */
  const handleViewOfficial = () => {
    setOfficialOpen((prev) => !prev)
  }

  const formatTokens = (value: number) => new Intl.NumberFormat(locale).format(value)

  return (
    <SettingsPanelShell
      titleKey="settings.customModel.title"
      descriptionKey="settings.customModel.description"
    >
      <div className="flex flex-col gap-4">
        <div className="flex items-center justify-between gap-3">
          <p className="text-xs text-muted-foreground">
            {officialModels.length > 0
              ? t('settings.customModel.officialHint', { count: officialModels.length })
              : t('settings.customModel.officialEmpty')}
          </p>
          <div className="flex shrink-0 items-center gap-2">
            {officialModels.length > 0 && (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                className="cursor-pointer"
                aria-expanded={officialOpen}
                onClick={handleViewOfficial}
              >
                {t('settings.customModel.officialAction')}
              </Button>
            )}
            <Button type="button" size="sm" className="cursor-pointer" onClick={openCreate}>
              <Plus className="size-4" aria-hidden />
              {t('settings.customModel.add')}
            </Button>
          </div>
        </div>

        {/* 官方模型只读列表: 点击「查看官方模型」就地展开, 不打断设置流程 */}
        {officialOpen && officialModels.length > 0 && (
          <div className={cn('overflow-hidden rounded-lg border', motionEnabled && 'motion-fade-up')}>
            <ul className="divide-y">
              {officialModels.map((model, index) => (
                <li
                  key={model.id}
                  className={cn(
                    'flex items-center justify-between gap-3 px-3 py-2',
                    motionEnabled && 'motion-list-item'
                  )}
                  style={motionEnabled ? ({ '--motion-index': index } as CSSProperties) : undefined}
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm">{model.display_name}</p>
                    <p className="truncate font-mono text-[11px] text-muted-foreground">
                      {model.provider} · {model.model_name}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {model.is_default && (
                      <Badge variant="outline">
                        {t('chat.modelPicker.defaultBadge')}
                      </Badge>
                    )}
                    <Badge variant="secondary">{t('chat.modelPicker.free')}</Badge>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}

        {state === 'loading' ? (
          <div className="flex items-center gap-2 rounded-lg border p-4 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" aria-hidden />
            {t('settings.customModel.loading')}
          </div>
        ) : state === 'error' ? (
          <div className="flex flex-col items-start gap-3 rounded-lg border p-4">
            <p className="text-sm text-muted-foreground">{t('settings.customModel.loadFailed')}</p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="cursor-pointer"
              onClick={() => void load()}
            >
              {t('settings.customModel.retry')}
            </Button>
          </div>
        ) : models.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed p-8 text-center">
            <Cpu className="size-8 text-muted-foreground" aria-hidden />
            <div>
              <p className="text-sm font-medium">{t('settings.customModel.emptyTitle')}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {t('settings.customModel.emptyDescription')}
              </p>
            </div>
            <Button type="button" size="sm" className="cursor-pointer" onClick={openCreate}>
              <Plus className="size-4" aria-hidden />
              {t('settings.customModel.add')}
            </Button>
          </div>
        ) : (
          <ul className="flex flex-col gap-2">
            {models.map((model) => {
              const busy = pendingId === model.id
              const unhealthy = model.health_status === 'unhealthy'
              return (
                <li key={model.id} className="rounded-lg border p-3">
                  <div className="flex items-start gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-medium">{model.display_name}</span>
                        <Badge variant="outline">{model.provider}</Badge>
                        {model.is_default && (
                          <Badge variant="secondary">
                            {t('settings.customModel.defaultBadge')}
                          </Badge>
                        )}
                        {!model.enabled && (
                          <Badge variant="ghost">
                            {t('settings.customModel.disabledBadge')}
                          </Badge>
                        )}
                        {unhealthy && (
                          <Badge variant="destructive">
                            {t('settings.customModel.unhealthyBadge')}
                          </Badge>
                        )}
                        {!model.is_default && (
                          <button
                            type="button"
                            className="cursor-pointer text-[11px] font-medium text-primary hover:underline disabled:cursor-not-allowed disabled:opacity-50"
                            disabled={busy}
                            onClick={() => void handleSetDefault(model)}
                          >
                            {t('settings.customModel.setDefaultAction')}
                          </button>
                        )}
                      </div>
                      <p className="mt-1 truncate font-mono text-xs text-muted-foreground">
                        {model.model_name} · {model.base_url}
                      </p>
                      <p className="mt-1 flex flex-wrap gap-x-2 gap-y-1 text-[11px] text-muted-foreground">
                        <span>
                          {model.supports_vision === 'auto'
                            ? t('settings.customModel.capability.visionAuto')
                            : model.supports_vision
                              ? t('settings.customModel.capability.vision')
                              : t('settings.customModel.capability.noVision')}
                        </span>
                        {model.supports_tools && (
                          <span>{t('settings.customModel.capability.tools')}</span>
                        )}
                        {model.supports_thinking && (
                          <span>{t('settings.customModel.capability.thinking')}</span>
                        )}
                        <span>
                          {t('settings.customModel.capability.context', {
                            tokens: formatTokens(model.context_window),
                          })}
                        </span>
                        {model.api_key_hint && <span>{model.api_key_hint}</span>}
                      </p>
                      {unhealthy && model.health_error && (
                        <p className="mt-1 flex items-start gap-1 text-[11px] text-destructive">
                          <AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden />
                          <span className="min-w-0 break-words">{model.health_error}</span>
                        </p>
                      )}
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      <Switch
                        checked={model.enabled}
                        disabled={busy}
                        aria-label={t('settings.customModel.toggleEnabled', {
                          name: model.display_name,
                        })}
                        onCheckedChange={(checked) => void handleToggleEnabled(model, checked)}
                      />
                      <Button
                        type="button"
                        size="icon-sm"
                        variant="ghost"
                        className="cursor-pointer"
                        aria-label={t('settings.customModel.edit', { name: model.display_name })}
                        title={t('settings.customModel.edit', { name: model.display_name })}
                        disabled={busy}
                        onClick={() => openEdit(model)}
                      >
                        <Pencil className="size-4" aria-hidden />
                      </Button>
                      <Button
                        type="button"
                        size="icon-sm"
                        variant="ghost"
                        className={cn('cursor-pointer', favoriteSet.has(model.id) && 'text-amber-500')}
                        aria-label={t(
                          favoriteSet.has(model.id)
                            ? 'settings.customModel.unfavorite'
                            : 'settings.customModel.favorite',
                          { name: model.display_name },
                        )}
                        title={t(
                          favoriteSet.has(model.id)
                            ? 'settings.customModel.unfavorite'
                            : 'settings.customModel.favorite',
                          { name: model.display_name },
                        )}
                        onClick={() => toggleFavorite(model.id)}
                      >
                        <Star
                          className={cn('size-4', favoriteSet.has(model.id) && 'fill-current')}
                          aria-hidden
                        />
                      </Button>
                      <Button
                        type="button"
                        size="icon-sm"
                        variant="ghost"
                        className="cursor-pointer text-destructive"
                        aria-label={t('settings.customModel.delete', { name: model.display_name })}
                        title={t('settings.customModel.delete', { name: model.display_name })}
                        disabled={busy}
                        onClick={() => setDeleteTarget(model)}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      <Sheet open={editorOpen} onOpenChange={setEditorOpen}>
        <SheetContent className="w-full sm:max-w-md">
          <SheetHeader>
            <SheetTitle>
              {t(editing ? 'settings.customModel.editor.editTitle' : 'settings.customModel.editor.createTitle')}
            </SheetTitle>
            <SheetDescription>
              {t('settings.customModel.editor.description')}
            </SheetDescription>
          </SheetHeader>

          <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-2">
            <div className="flex flex-col gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="custom-model-name">{t('settings.customModel.field.displayName')}</Label>
                <Input
                  id="custom-model-name"
                  value={form.display_name}
                  onChange={(event) => patchForm({ display_name: event.target.value })}
                  placeholder={t('settings.customModel.field.displayNamePlaceholder')}
                  maxLength={128}
                  disabled={saving}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="custom-model-provider">
                  {t('settings.customModel.field.provider')}
                </Label>
                <Select
                  value={form.provider}
                  onValueChange={(value) => handleProviderChange(value as ModelProviderKind)}
                >
                  <SelectTrigger id="custom-model-provider" disabled={saving}>
                    <span className="truncate">{form.provider}</span>
                  </SelectTrigger>
                  <SelectContent>
                    {PROVIDERS.map((provider) => (
                      <SelectItem key={provider} value={provider}>
                        {provider}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="custom-model-base-url">
                  {t('settings.customModel.field.baseUrl')}
                </Label>
                <Input
                  id="custom-model-base-url"
                  value={form.base_url}
                  onChange={(event) => patchForm({ base_url: event.target.value })}
                  placeholder={PROVIDER_PRESETS[form.provider]}
                  spellCheck={false}
                  disabled={saving}
                />
                <p className="text-xs text-muted-foreground">
                  {t('settings.customModel.field.baseUrlHint')}
                </p>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="custom-model-model-name">
                  {t('settings.customModel.field.modelName')}
                </Label>
                <Input
                  id="custom-model-model-name"
                  value={form.model_name}
                  onChange={(event) => patchForm({ model_name: event.target.value })}
                  placeholder={t('settings.customModel.field.modelNamePlaceholder')}
                  spellCheck={false}
                  disabled={saving}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="custom-model-api-key">{t('settings.customModel.field.apiKey')}</Label>
                <Input
                  id="custom-model-api-key"
                  type="password"
                  value={form.api_key}
                  onChange={(event) => patchForm({ api_key: event.target.value })}
                  placeholder={editing?.api_key_hint ?? t('settings.customModel.field.apiKeyPlaceholder')}
                  autoComplete="off"
                  disabled={saving}
                />
                <p className="text-xs text-muted-foreground">
                  {editing
                    ? t('settings.customModel.field.apiKeyKeepHint')
                    : t('settings.customModel.field.apiKeyHint')}
                </p>
              </div>

              <fieldset className="space-y-3 rounded-lg border p-3">
                <legend className="px-1 text-xs font-medium">
                  {t('settings.customModel.section.capability')}
                </legend>
                <div className="space-y-1.5">
                  <p className="text-xs font-medium">
                    {t('settings.customModel.field.supportsVision')}
                  </p>
                  <SegmentedControl
                    ariaLabel={t('settings.customModel.field.supportsVision')}
                    value={form.supports_vision}
                    onChange={(value) => patchForm({ supports_vision: value })}
                    options={[
                      { value: 'auto', label: t('settings.customModel.vision.auto') },
                      { value: 'true', label: t('settings.customModel.vision.on') },
                      { value: 'false', label: t('settings.customModel.vision.off') },
                    ]}
                  />
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-xs font-medium">
                    {t('settings.customModel.field.supportsTools')}
                  </span>
                  <Switch
                    checked={form.supports_tools}
                    aria-label={t('settings.customModel.field.supportsTools')}
                    onCheckedChange={(checked) => patchForm({ supports_tools: checked })}
                  />
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-xs font-medium">
                    {t('settings.customModel.field.supportsThinking')}
                  </span>
                  <Switch
                    checked={form.supports_thinking}
                    aria-label={t('settings.customModel.field.supportsThinking')}
                    onCheckedChange={(checked) => patchForm({ supports_thinking: checked })}
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="custom-model-context">
                      {t('settings.customModel.field.contextWindow')}
                    </Label>
                    <Input
                      id="custom-model-context"
                      inputMode="numeric"
                      value={form.context_window}
                      onChange={(event) =>
                        patchForm({ context_window: event.target.value.replace(/\D/g, '') })
                      }
                      disabled={saving}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="custom-model-max-output">
                      {t('settings.customModel.field.maxOutputTokens')}
                    </Label>
                    <Input
                      id="custom-model-max-output"
                      inputMode="numeric"
                      value={form.max_output_tokens}
                      onChange={(event) =>
                        patchForm({ max_output_tokens: event.target.value.replace(/\D/g, '') })
                      }
                      disabled={saving}
                    />
                  </div>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="custom-model-reasoning-effort">
                    {t('settings.customModel.field.reasoningEffort')}
                  </Label>
                  <Select
                    value={form.reasoning_effort}
                    onValueChange={(value) =>
                      patchForm({
                        reasoning_effort: value as ModelForm['reasoning_effort'],
                      })
                    }
                  >
                    <SelectTrigger
                      id="custom-model-reasoning-effort"
                      disabled={saving || !form.supports_thinking}
                    >
                      <span className="truncate">
                        {t(`settings.customModel.reasoningEffort.${form.reasoning_effort}`)}
                      </span>
                    </SelectTrigger>
                    <SelectContent>
                      {(['low', 'medium', 'high', 'max', 'xhigh'] as const).map((effort) => (
                        <SelectItem key={effort} value={effort}>
                          {t(`settings.customModel.reasoningEffort.${effort}`)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    {t('settings.customModel.field.reasoningEffortHint')}
                  </p>
                </div>
              </fieldset>

              <details className="rounded-lg border">
                <summary className="cursor-pointer p-3 text-xs font-medium">
                  {t('settings.customModel.section.advanced')}
                </summary>
                <div className="flex flex-col gap-3 border-t p-3">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="custom-model-temperature">
                        {t('settings.customModel.field.temperature')}
                      </Label>
                      <Input
                        id="custom-model-temperature"
                        inputMode="decimal"
                        value={form.temperature}
                        onChange={(event) => patchForm({ temperature: event.target.value })}
                        placeholder="0.7"
                        disabled={saving}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="custom-model-thinking-mode">
                        {t('settings.customModel.field.thinkingMode')}
                      </Label>
                      <Select
                        value={form.thinking_mode}
                        onValueChange={(value) =>
                          patchForm({ thinking_mode: value as ModelForm['thinking_mode'] })
                        }
                      >
                        <SelectTrigger id="custom-model-thinking-mode" disabled={saving}>
                          <span className="truncate">{form.thinking_mode}</span>
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="enabled">
                            {t('settings.customModel.thinkingMode.enabled')}
                          </SelectItem>
                          <SelectItem value="disabled">
                            {t('settings.customModel.thinkingMode.disabled')}
                          </SelectItem>
                          <SelectItem value="off">
                            {t('settings.customModel.thinkingMode.off')}
                          </SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="custom-model-max-retries">
                        {t('settings.customModel.field.maxRetries')}
                      </Label>
                      <Input
                        id="custom-model-max-retries"
                        inputMode="numeric"
                        value={form.max_retries}
                        onChange={(event) =>
                          patchForm({ max_retries: event.target.value.replace(/\D/g, '') })
                        }
                        placeholder="5"
                        disabled={saving}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="custom-model-timeout">
                        {t('settings.customModel.field.timeoutSeconds')}
                      </Label>
                      <Input
                        id="custom-model-timeout"
                        inputMode="numeric"
                        value={form.timeout_seconds}
                        onChange={(event) =>
                          patchForm({ timeout_seconds: event.target.value.replace(/\D/g, '') })
                        }
                        placeholder="300"
                        disabled={saving}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="custom-model-concurrency">
                        {t('settings.customModel.field.maxConcurrency')}
                      </Label>
                      <Input
                        id="custom-model-concurrency"
                        inputMode="numeric"
                        value={form.max_concurrency}
                        onChange={(event) =>
                          patchForm({ max_concurrency: event.target.value.replace(/\D/g, '') })
                        }
                        placeholder="0"
                        disabled={saving}
                      />
                    </div>
                  </div>
                </div>
              </details>

              {formError && <p className="text-xs text-destructive">{t(formError)}</p>}

              {probe && (
                <div
                  className={cn(
                    'flex items-start gap-2 rounded-md border p-2 text-xs',
                    probe.success
                      ? 'border-emerald-500/40 bg-emerald-500/5 text-emerald-600 dark:text-emerald-400'
                      : 'border-destructive/40 bg-destructive/5 text-destructive',
                  )}
                >
                  {probe.success ? (
                    <CheckCircle2 className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  ) : (
                    <XCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  )}
                  <span className="min-w-0 break-words">
                    {probe.success
                      ? t('settings.customModel.test.success', { latency: probe.latency_ms })
                      : probe.message}
                  </span>
                </div>
              )}
            </div>
          </div>

          <SheetFooter className="flex-row justify-between gap-2 border-t">
            <Button
              type="button"
              variant="outline"
              className="cursor-pointer"
              disabled={testing || saving}
              onClick={() => void handleTest()}
            >
              {testing && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {testing ? t('settings.customModel.test.running') : t('settings.customModel.test.action')}
            </Button>
            <Button
              type="button"
              className="cursor-pointer"
              disabled={saving || testing}
              onClick={() => void handleSave()}
            >
              {saving && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {saving ? t('settings.customModel.saving') : t('settings.customModel.save')}
            </Button>
          </SheetFooter>
        </SheetContent>
      </Sheet>

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title={t('settings.customModel.deleteTitle')}
        description={t('settings.customModel.deleteDescription', {
          name: deleteTarget?.display_name ?? '',
        })}
        confirmText={t('settings.customModel.deleteConfirm')}
        loading={deleting}
        onConfirm={() => void handleDelete()}
      />
    </SettingsPanelShell>
  )
}
