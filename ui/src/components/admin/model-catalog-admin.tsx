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
 * 系统管理 - 模型供应商(模型目录)
 *
 * 四视图: 分类模型 / 官方问答模型(可增删改, 倍率 0 为免费、非 0 为收费) / 个人模型(只读, 可强制停用) / 用量报表。
 * 官方模型支持配额、健康巡检与默认模型互斥; 密钥只写不读, 列表仅回末四位提示串。
 */
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react'
import { deferTask } from '@/lib/ui/defer'
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Cpu,
  Loader2,
  MessagesSquare,
  Pencil,
  Plus,
  Star,
  Trash2,
  Users,
  XCircle,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { DataPagination } from '@/components/ui/data-pagination'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { Select, SelectContent, SelectItem, SelectTrigger } from '@/components/ui/select'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Switch } from '@/components/ui/switch'
import { ModelUsagePanel } from '@/components/admin/model-usage'
import { AdminSectionLayout, type AdminSectionTab } from '@/components/admin/admin-section-layout'
import { useI18n } from '@/i18n/provider'
import { useAuth } from '@/providers/auth-provider'
import { useMotion } from '@/providers/motion-provider'
import type { MessageKey } from '@/i18n/types'
import { cn } from '@/lib/utils'
import { modelApi } from '@/lib/api'
import { notifyModelCatalogChanged } from '@/lib/chat/model-selection'
import type {
  AdminLLMModel,
  AdminLLMModelPayload,
  ModelParams,
  ModelProbeResult,
  ModelProviderKind,
  ModelUsageRow,
} from '@/lib/api/types'

type AdminView = 'classification' | 'official' | 'personal' | 'usage'
type EditorKind = 'official' | 'classification'

/** 各协议默认接入地址(切换协议且地址为空/仍为预设时自动填充) */
const PROVIDER_PRESETS: Record<ModelProviderKind, string> = {
  openai: 'https://api.openai.com/v1',
  anthropic: 'https://api.anthropic.com/v1',
  gemini: 'https://generativelanguage.googleapis.com/v1beta',
}

const PROVIDERS: readonly ModelProviderKind[] = ['openai', 'anthropic', 'gemini']

const DEFAULT_CONTEXT_WINDOW = 64000
const DEFAULT_MAX_OUTPUT_TOKENS = 8192

type VisionState = 'auto' | 'true' | 'false'

/** 编辑抽屉表单(数字用字符串承载, 留空表示使用默认值) */
type AdminForm = {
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
  daily_request_limit: string
  daily_token_limit: string
  temperature: string
  credit_multiplier: string
  cached_token_weight: string
  thinking_mode: 'enabled' | 'disabled' | 'off'
  reasoning_effort: 'low' | 'medium' | 'high' | 'max' | 'xhigh'
  max_retries: string
  timeout_seconds: string
  max_concurrency: string
}

const EMPTY_FORM: AdminForm = {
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
  daily_request_limit: '0',
  daily_token_limit: '0',
  temperature: '',
  credit_multiplier: '1',
  cached_token_weight: '',
  thinking_mode: 'enabled',
  reasoning_effort: 'high',
  max_retries: '',
  timeout_seconds: '',
  max_concurrency: '',
}

/** 分类模型默认表单: 固定关闭思考 + low, 输出上限更保守 */
const CLASSIFICATION_FORM: AdminForm = {
  ...EMPTY_FORM,
  max_output_tokens: '4096',
  temperature: '0.3',
  thinking_mode: 'disabled',
  reasoning_effort: 'low',
}

/**
 * 由已有官方模型回填表单
 *
 * Args:
 *   model: 官方模型条目
 *
 * Returns:
 *   编辑抽屉初始表单
 */
function formFromModel(model: AdminLLMModel): AdminForm {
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
    daily_request_limit: String(model.daily_request_limit),
    daily_token_limit: String(model.daily_token_limit),
    temperature: asText(params.temperature),
    credit_multiplier: asText(params.credit_multiplier ?? 1),
    cached_token_weight: asText(params.cached_token_weight),
    thinking_mode: (params.thinking_mode as AdminForm['thinking_mode']) ?? 'enabled',
    reasoning_effort: (params.reasoning_effort as AdminForm['reasoning_effort']) ?? 'high',
    max_retries: asText(params.max_retries),
    timeout_seconds: asText(params.timeout_seconds),
    max_concurrency: asText(params.max_concurrency),
  }
}

/**
 * 表单转官方模型请求体
 *
 * Args:
 *   form: 编辑抽屉表单
 *   editing: 正在编辑的模型(新建时为 null)
 *
 * Returns:
 *   官方模型请求体
 */
function toPayload(form: AdminForm, editing: AdminLLMModel | null): AdminLLMModelPayload {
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
  const creditMultiplier = numberParam(form.credit_multiplier)
  if (creditMultiplier !== undefined) params.credit_multiplier = creditMultiplier
  const cachedWeight = numberParam(form.cached_token_weight)
  if (cachedWeight !== undefined) params.cached_token_weight = cachedWeight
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
    daily_request_limit: Number(form.daily_request_limit) || 0,
    daily_token_limit: Number(form.daily_token_limit) || 0,
    params,
  }
}

/** 校验表单必填项 */
function validateForm(form: AdminForm): MessageKey | null {
  if (!form.display_name.trim()) return 'admin.models.error.nameRequired'
  if (!form.base_url.trim()) return 'admin.models.error.baseUrlRequired'
  if (!form.model_name.trim()) return 'admin.models.error.modelNameRequired'
  if (form.credit_multiplier.trim()) {
    const multiplier = Number(form.credit_multiplier)
    if (!Number.isFinite(multiplier) || multiplier < 0) {
      return 'admin.models.error.creditMultiplierInvalid'
    }
  }
  if (form.cached_token_weight.trim()) {
    const cachedWeight = Number(form.cached_token_weight)
    if (!Number.isFinite(cachedWeight) || cachedWeight < 0 || cachedWeight > 1) {
      return 'admin.models.error.cachedTokenWeightInvalid'
    }
  }
  return null
}

export function ModelCatalogAdmin() {
  const { t, locale } = useI18n()
  const { can } = useAuth()
  const { enabled: motionEnabled } = useMotion()
  const canRead = can('admin.model.read')
  const canWrite = can('admin.model.write')
  const [view, setView] = useState<AdminView>('official')
  const [officialModels, setOfficialModels] = useState<AdminLLMModel[]>([])
  const [personalModels, setPersonalModels] = useState<AdminLLMModel[]>([])
  const [officialPage, setOfficialPage] = useState(1)
  const [personalPage, setPersonalPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [officialTotal, setOfficialTotal] = useState(0)
  const [personalTotal, setPersonalTotal] = useState(0)
  const [unhealthyTotal, setUnhealthyTotal] = useState(0)
  const [classification, setClassification] = useState<AdminLLMModel | null>(null)
  const [usageToday, setUsageToday] = useState<Record<string, ModelUsageRow>>({})
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [editorOpen, setEditorOpen] = useState(false)
  const [editorKind, setEditorKind] = useState<EditorKind>('official')
  const [editing, setEditing] = useState<AdminLLMModel | null>(null)
  const [form, setForm] = useState<AdminForm>(EMPTY_FORM)
  const [formError, setFormError] = useState<MessageKey | null>(null)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [probe, setProbe] = useState<ModelProbeResult | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<AdminLLMModel | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [resetOpen, setResetOpen] = useState(false)
  const [resetting, setResetting] = useState(false)

  const load = useCallback(async () => {
    if (!canRead) return
    setState('loading')
    try {
      const today = new Date()
      const iso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(
        today.getDate(),
      ).padStart(2, '0')}`
      const [officialList, personalList, usage, classificationData] = await Promise.all([
        modelApi.listAdminModels('official', { page: officialPage, page_size: pageSize }),
        modelApi.listAdminModels('personal', { page: personalPage, page_size: pageSize }),
        modelApi.getAdminModelUsage(iso, iso, 'model'),
        modelApi.getClassificationModel(),
      ])
      const official = (officialList.models ?? []).filter(
        (model) => model.scope === 'official' && !model.params?.derived_role,
      )
      const personal = (personalList.models ?? []).filter(
        (model) => model.scope === 'personal',
      )
      setOfficialModels(official)
      setPersonalModels(personal)
      setOfficialTotal(officialList.pagination?.total ?? official.length)
      setPersonalTotal(personalList.pagination?.total ?? personal.length)
      setUnhealthyTotal(
        officialList.unhealthy_count
          ?? official.filter((model) => model.health_status === 'unhealthy').length,
      )
      setClassification(classificationData.model ?? null)
      const snapshot: Record<string, ModelUsageRow> = {}
      ;(usage.rows ?? []).forEach((row) => {
        snapshot[row.key] = row
      })
      setUsageToday(snapshot)
      setState('ready')
    } catch {
      setState('error')
    }
  }, [canRead, officialPage, pageSize, personalPage])

  useEffect(() => {
    if (!canRead) return
    deferTask(load)
  }, [canRead, load])

  const viewTabs = useMemo<AdminSectionTab<AdminView>[]>(
    () => [
      {
        value: 'classification',
        label: t('admin.models.view.classification'),
        hint: t('admin.models.view.classificationHint'),
        icon: Cpu,
      },
      {
        value: 'official',
        label: t('admin.models.view.official'),
        hint: t('admin.models.view.officialHint'),
        icon: MessagesSquare,
      },
      {
        value: 'personal',
        label: t('admin.models.view.personal'),
        hint: t('admin.models.view.personalHint'),
        icon: Users,
      },
      {
        value: 'usage',
        label: t('admin.models.view.usage'),
        hint: t('admin.models.view.usageHint'),
        icon: BarChart3,
      },
    ],
    [t],
  )

  /** 顶部统计: 官方数量 / 今日请求 / 今日 Token / 异常模型数 */
  const stats = useMemo(() => {
    const rows = Object.values(usageToday)
    return {
      official: officialTotal,
      requests: rows.reduce((sum, row) => sum + row.request_count, 0),
      tokens: rows.reduce((sum, row) => sum + row.total_tokens, 0),
      unhealthy: unhealthyTotal,
    }
  }, [officialTotal, unhealthyTotal, usageToday])

  const handlePageSizeChange = (nextSize: number) => {
    setPageSize(nextSize)
    setOfficialPage(1)
    setPersonalPage(1)
  }

  const formatNumber = (value: number) => new Intl.NumberFormat(locale).format(value)

  /** 配额文案: 双上限都为 0 时显示「不限」, 否则分别展示次数与 token */
  const quotaLabel = (model: AdminLLMModel) => {
    if (model.daily_request_limit === 0 && model.daily_token_limit === 0) {
      return t('admin.models.quotaUnlimited')
    }
    return t('admin.models.quota', {
      requests:
        model.daily_request_limit > 0
          ? formatNumber(model.daily_request_limit)
          : t('admin.models.quotaUnlimited'),
      tokens:
        model.daily_token_limit > 0
          ? formatNumber(model.daily_token_limit)
          : t('admin.models.quotaUnlimited'),
    })
  }

  const patchForm = (patch: Partial<AdminForm>) => {
    setForm((current) => ({ ...current, ...patch }))
    setProbe(null)
  }

  const handleProviderChange = (provider: ModelProviderKind) => {
    const currentBase = form.base_url.trim()
    const isPreset = Object.values(PROVIDER_PRESETS).includes(currentBase)
    patchForm({
      provider,
      ...(!currentBase || isPreset ? { base_url: PROVIDER_PRESETS[provider] } : {}),
    })
  }

  const openCreate = () => {
    if (!canWrite) return
    setEditorKind('official')
    setEditing(null)
    setForm(EMPTY_FORM)
    setFormError(null)
    setProbe(null)
    setEditorOpen(true)
  }

  const openCreateClassification = () => {
    if (!canWrite) return
    setEditorKind('classification')
    setEditing(null)
    setForm(CLASSIFICATION_FORM)
    setFormError(null)
    setProbe(null)
    setEditorOpen(true)
  }

  const openEdit = (model: AdminLLMModel, kind: EditorKind = 'official') => {
    if (!canWrite) return
    setEditorKind(kind)
    setEditing(model)
    setForm(formFromModel(model))
    setFormError(null)
    setProbe(null)
    setEditorOpen(true)
  }

  const handleSave = async () => {
    if (!canWrite) return
    const error = validateForm(form)
    if (error) {
      setFormError(error)
      return
    }
    setFormError(null)
    setSaving(true)
    try {
      const payload = toPayload(form, editing)
      if (editorKind === 'classification') {
        await modelApi.saveClassificationModel(payload)
      } else if (editing) {
        await modelApi.updateAdminModel(editing.id, payload)
      } else {
        await modelApi.createAdminModel(payload)
      }
      setEditorOpen(false)
      notifyModelCatalogChanged()
      toast.success(t(editing ? 'admin.models.saveUpdated' : 'admin.models.saveCreated'))
      await load()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.models.error.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const handleTest = async () => {
    if (!canWrite) return
    if (!form.base_url.trim()) {
      setFormError('admin.models.error.baseUrlRequired')
      return
    }
    if (!form.model_name.trim()) {
      setFormError('admin.models.error.modelNameRequired')
      return
    }
    if (!form.api_key.trim() && !editing) {
      toast.error(t('admin.models.test.apiKeyRequired'))
      return
    }
    setFormError(null)
    setTesting(true)
    setProbe(null)
    try {
      const apiKey = form.api_key.trim()
      const result = await modelApi.testAdminModel({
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
        toast.success(t('admin.models.test.success', { latency: result.latency_ms }))
      } else {
        toast.error(result.message || t('admin.models.test.failed'))
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : t('admin.models.test.failed')
      setProbe({ success: false, message, latency_ms: 0 })
      toast.error(message)
    } finally {
      setTesting(false)
    }
  }

  const handleToggleEnabled = async (model: AdminLLMModel, enabled: boolean) => {
    if (!canWrite) return
    setBusyId(model.id)
    try {
      await modelApi.setAdminModelEnabled(model.id, enabled)
      notifyModelCatalogChanged()
      await load()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.models.actionFailed'))
    } finally {
      setBusyId(null)
    }
  }

  const handleSetDefault = async (model: AdminLLMModel) => {
    if (!canWrite) return
    setBusyId(model.id)
    try {
      await modelApi.setAdminModelDefault(model.id)
      notifyModelCatalogChanged()
      await load()
      toast.success(t('admin.models.defaultSet'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.models.actionFailed'))
    } finally {
      setBusyId(null)
    }
  }

  const handleProbe = async (model: AdminLLMModel) => {
    if (!canWrite) return
    setBusyId(model.id)
    try {
      const result = await modelApi.probeAdminModel(model.id)
      notifyModelCatalogChanged()
      if (result.success) {
        toast.success(t('admin.models.probeSuccess', { latency: result.latency_ms }))
      } else {
        toast.error(result.message || t('admin.models.probeFailed'))
      }
      await load()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.models.probeFailed'))
    } finally {
      setBusyId(null)
    }
  }

  const handleDelete = async () => {
    if (!canWrite || !deleteTarget) return
    setDeleting(true)
    try {
      await modelApi.deleteAdminModel(deleteTarget.id)
      setDeleteTarget(null)
      notifyModelCatalogChanged()
      await load()
      toast.success(t('admin.models.deleteDone'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.models.actionFailed'))
    } finally {
      setDeleting(false)
    }
  }

  const handleResetClassification = async () => {
    if (!canWrite) return
    setResetting(true)
    try {
      await modelApi.deleteClassificationModel()
      setResetOpen(false)
      notifyModelCatalogChanged()
      await load()
      toast.success(t('admin.models.classification.resetDone'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.models.actionFailed'))
    } finally {
      setResetting(false)
    }
  }

  const renderStats = () => (
    <div className={cn('grid shrink-0 gap-3 sm:grid-cols-2 lg:grid-cols-4', motionEnabled && 'motion-fade-up')}>
      {(
        [
          { key: 'official', label: t('admin.models.stat.official'), value: stats.official },
          { key: 'requests', label: t('admin.models.stat.todayRequests'), value: stats.requests },
          { key: 'tokens', label: t('admin.models.stat.todayTokens'), value: stats.tokens },
          { key: 'unhealthy', label: t('admin.models.stat.unhealthy'), value: stats.unhealthy },
        ] as const
      ).map((item, index) => (
        <div
          key={item.key}
          className={cn('rounded-lg border p-3', motionEnabled && 'motion-list-item')}
          style={
            motionEnabled
              ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
              : undefined
          }
        >
          <p className="text-xs text-muted-foreground">{item.label}</p>
          <p className="mt-1 text-xl font-semibold tabular-nums">{formatNumber(item.value)}</p>
        </div>
      ))}
    </div>
  )

  const renderOfficial = () => {
    if (officialTotal === 0 && officialModels.length === 0) {
      return (
        <div className={cn('flex flex-col items-center gap-3 rounded-lg border border-dashed p-8 text-center', motionEnabled && 'motion-fade-up')}>
          <p className="text-sm font-medium">{t('admin.models.emptyOfficial')}</p>
          <p className="text-xs text-muted-foreground">{t('admin.models.emptyOfficialHint')}</p>
          {canWrite && (
            <Button type="button" size="sm" className="cursor-pointer" onClick={openCreate}>
              <Plus className="size-4" aria-hidden />
              {t('admin.models.add')}
            </Button>
          )}
        </div>
      )
    }

    return (
      <div className="flex min-h-0 flex-1 flex-col gap-3">
      <ul className={cn('flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pb-1 pr-1', motionEnabled && 'motion-fade-up')}>
        {officialModels.map((model, index) => {
          const busy = busyId === model.id
          const usage = usageToday[model.id]
          const unhealthy = model.health_status === 'unhealthy'
          return (
            <li
              key={model.id}
              className={cn('rounded-lg border p-3', motionEnabled && 'motion-list-item')}
              style={
                motionEnabled
                  ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                  : undefined
              }
            >
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={cn(
                        'size-2 rounded-full',
                        model.health_status === 'healthy'
                          ? 'bg-success-500'
                          : unhealthy
                            ? 'bg-destructive'
                            : 'bg-muted-foreground/40',
                      )}
                      aria-hidden
                    />
                    <span className="truncate text-sm font-medium">{model.display_name}</span>
                    <Badge variant="outline">{model.provider}</Badge>
                    {model.is_default && (
                      <Badge variant="secondary">{t('admin.models.badge.default')}</Badge>
                    )}
                    {!model.enabled && (
                      <Badge variant="ghost">{t('admin.models.badge.disabled')}</Badge>
                    )}
                    {unhealthy && (
                      <Badge variant="destructive">{t('admin.models.badge.unhealthy')}</Badge>
                    )}
                  </div>
                  <p className="mt-1 truncate font-mono text-xs text-muted-foreground">
                    {model.model_name} · {model.base_url}
                  </p>
                  <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    <span>{quotaLabel(model)}</span>
                    <span>
                      {t('admin.models.todayUsage', {
                        requests: formatNumber(usage?.request_count ?? 0),
                        tokens: formatNumber(usage?.total_tokens ?? 0),
                      })}
                    </span>
                    {model.api_key_hint && <span>{model.api_key_hint}</span>}
                  </p>
                  {unhealthy && model.health_error && (
                    <p className="mt-1 flex items-start gap-1 text-xs text-destructive">
                      <AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden />
                      <span className="min-w-0 break-words">{model.health_error}</span>
                    </p>
                  )}
                </div>
                {canWrite && <div className="flex shrink-0 items-center gap-1">
                  <Switch
                    checked={model.enabled}
                    disabled={busy}
                    aria-label={t('admin.models.toggleEnabled', { name: model.display_name })}
                    onCheckedChange={(checked) => void handleToggleEnabled(model, checked)}
                  />
                  <Button
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    className="cursor-pointer"
                    aria-label={t('admin.models.probe', { name: model.display_name })}
                    title={t('admin.models.probe', { name: model.display_name })}
                    disabled={busy}
                    onClick={() => void handleProbe(model)}
                  >
                    <Activity className="size-4" aria-hidden />
                  </Button>
                  <Button
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    className="cursor-pointer"
                    aria-label={t('admin.models.edit', { name: model.display_name })}
                    title={t('admin.models.edit', { name: model.display_name })}
                    disabled={busy}
                    onClick={() => openEdit(model)}
                  >
                    <Pencil className="size-4" aria-hidden />
                  </Button>
                  <Button
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    className={cn('cursor-pointer', model.is_default && 'text-primary')}
                    aria-label={t('admin.models.setDefault', { name: model.display_name })}
                    title={t('admin.models.setDefault', { name: model.display_name })}
                    disabled={busy || model.is_default}
                    onClick={() => void handleSetDefault(model)}
                  >
                    <Star
                      className={cn('size-4', model.is_default && 'fill-current')}
                      aria-hidden
                    />
                  </Button>
                  <Button
                    type="button"
                    size="icon-sm"
                    variant="ghost"
                    className="cursor-pointer text-destructive"
                    aria-label={t('admin.models.delete', { name: model.display_name })}
                    title={t('admin.models.delete', { name: model.display_name })}
                    disabled={busy}
                    onClick={() => setDeleteTarget(model)}
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </div>}
              </div>
            </li>
          )
        })}
      </ul>
      <DataPagination
        className="shrink-0"
        page={officialPage}
        pageSize={pageSize}
        total={officialTotal}
        loading={state === 'loading'}
        onPageChange={setOfficialPage}
        onPageSizeChange={handlePageSizeChange}
      />
      </div>
    )
  }

  const renderClassification = () => {
    if (!classification) {
      return (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed p-8 text-center">
          <Cpu className="size-6 text-muted-foreground" aria-hidden />
          <p className="text-sm font-medium">{t('admin.models.classification.empty')}</p>
          <p className="max-w-lg text-xs text-muted-foreground">
            {t('admin.models.classification.fallbackHint')}
          </p>
          {canWrite && (
            <Button
              type="button"
              size="sm"
              className="cursor-pointer"
              onClick={openCreateClassification}
            >
              <Plus className="size-4" aria-hidden />
              {t('admin.models.classification.configure')}
            </Button>
          )}
        </div>
      )
    }

    const busy = busyId === classification.id
    const unhealthy = classification.health_status === 'unhealthy'
    return (
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pb-1 pr-1">
        <div className="rounded-lg border p-3">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={cn(
                    'size-2 rounded-full',
                    classification.health_status === 'healthy'
                      ? 'bg-success-500'
                      : unhealthy
                        ? 'bg-destructive'
                        : 'bg-muted-foreground/40',
                  )}
                  aria-hidden
                />
                <span className="truncate text-sm font-medium">
                  {classification.display_name}
                </span>
                <Badge variant="outline">{classification.provider}</Badge>
                {!classification.enabled && (
                  <Badge variant="ghost">{t('admin.models.badge.disabled')}</Badge>
                )}
                {unhealthy && (
                  <Badge variant="destructive">{t('admin.models.badge.unhealthy')}</Badge>
                )}
              </div>
              <p className="mt-1 truncate font-mono text-xs text-muted-foreground">
                {classification.model_name} · {classification.base_url}
              </p>
              <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                <span>{t('admin.models.classification.fixedParams')}</span>
                {classification.api_key_hint && <span>{classification.api_key_hint}</span>}
              </p>
              {unhealthy && classification.health_error && (
                <p className="mt-1 flex items-start gap-1 text-xs text-destructive">
                  <AlertTriangle className="mt-0.5 size-3 shrink-0" aria-hidden />
                  <span className="min-w-0 break-words">{classification.health_error}</span>
                </p>
              )}
            </div>
            {canWrite && <div className="flex shrink-0 items-center gap-1">
              <Switch
                checked={classification.enabled}
                disabled={busy}
                aria-label={t('admin.models.toggleEnabled', {
                  name: classification.display_name,
                })}
                onCheckedChange={(checked) =>
                  void handleToggleEnabled(classification, checked)
                }
              />
              <Button
                type="button"
                size="icon-sm"
                variant="ghost"
                className="cursor-pointer"
                aria-label={t('admin.models.probe', { name: classification.display_name })}
                title={t('admin.models.probe', { name: classification.display_name })}
                disabled={busy}
                onClick={() => void handleProbe(classification)}
              >
                <Activity className="size-4" aria-hidden />
              </Button>
              <Button
                type="button"
                size="icon-sm"
                variant="ghost"
                className="cursor-pointer"
                aria-label={t('admin.models.edit', { name: classification.display_name })}
                title={t('admin.models.edit', { name: classification.display_name })}
                disabled={busy}
                onClick={() => openEdit(classification, 'classification')}
              >
                <Pencil className="size-4" aria-hidden />
              </Button>
              <Button
                type="button"
                size="icon-sm"
                variant="ghost"
                className="cursor-pointer text-destructive"
                aria-label={t('admin.models.classification.reset')}
                title={t('admin.models.classification.reset')}
                disabled={busy}
                onClick={() => setResetOpen(true)}
              >
                <Trash2 className="size-4" aria-hidden />
              </Button>
            </div>}
          </div>
        </div>
        <p className="text-xs text-muted-foreground">
          {t('admin.models.classification.note')}
        </p>
      </div>
    )
  }

  const renderPersonal = () => {
    if (personalTotal === 0 && personalModels.length === 0) {
      return (
        <p className={cn('rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground', motionEnabled && 'motion-fade-up')}>
          {t('admin.models.emptyPersonal')}
        </p>
      )
    }

    return (
      <div className="flex min-h-0 flex-1 flex-col gap-2">
        <p className="shrink-0 text-xs text-muted-foreground">{t('admin.models.personal.readonlyHint')}</p>
        <div className="min-h-0 flex-1 overflow-y-auto pb-1 pr-1">
        <div className={cn('overflow-x-auto rounded-lg border', motionEnabled && 'motion-fade-up')}>
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">{t('admin.models.personal.user')}</th>
                <th className="px-3 py-2 font-medium">{t('admin.models.personal.name')}</th>
                <th className="px-3 py-2 font-medium">{t('admin.models.personal.model')}</th>
                <th className="px-3 py-2 font-medium">{t('admin.models.personal.status')}</th>
                <th className="px-3 py-2 text-right font-medium">
                  {t('admin.models.personal.today')}
                </th>
                <th className="px-3 py-2 text-right font-medium">
                  {t('admin.models.personal.action')}
                </th>
              </tr>
            </thead>
            <tbody>
              {personalModels.map((model, index) => {
                const usage = usageToday[model.id]
                const busy = busyId === model.id
                return (
                  <tr
                    key={model.id}
                    className={cn('border-t', motionEnabled && 'motion-list-item')}
                    style={
                      motionEnabled
                        ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                        : undefined
                    }
                  >
                    <td className="max-w-48 truncate px-3 py-2">
                      {model.owner_email || model.owner_username || model.owner_user_id || '-'}
                    </td>
                    <td className="max-w-48 truncate px-3 py-2">{model.display_name}</td>
                    <td className="max-w-56 truncate px-3 py-2 font-mono text-xs text-muted-foreground">
                      {model.provider} · {model.model_name}
                    </td>
                    <td className="px-3 py-2">
                      <Badge variant={model.enabled ? 'secondary' : 'ghost'}>
                        {model.enabled
                          ? t('admin.models.personal.enabled')
                          : t('admin.models.personal.disabled')}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {t('admin.models.personal.todayValue', {
                        requests: formatNumber(usage?.request_count ?? 0),
                        tokens: formatNumber(usage?.total_tokens ?? 0),
                      })}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {canWrite && (
                        <Button
                          type="button"
                          size="xs"
                          variant="outline"
                          className="cursor-pointer"
                          disabled={busy || !model.enabled}
                          onClick={() => void handleToggleEnabled(model, false)}
                        >
                          {t('admin.models.personal.forceDisable')}
                        </Button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        </div>
        <DataPagination
          className="shrink-0"
          page={personalPage}
          pageSize={pageSize}
          total={personalTotal}
          loading={state === 'loading'}
          onPageChange={setPersonalPage}
          onPageSizeChange={handlePageSizeChange}
        />
      </div>
    )
  }

  if (!canRead) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3">
        <div>
          <h3 className="text-lg font-medium">{t('admin.models.title')}</h3>
          <p className="mt-1 text-sm text-muted-foreground">{t('admin.models.description')}</p>
        </div>
        <p className="text-sm text-muted-foreground">{t('admin.models.noReadPermission')}</p>
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      <div className="flex shrink-0 flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-medium">{t('admin.models.title')}</h3>
          <p className="mt-1 text-sm text-muted-foreground">{t('admin.models.description')}</p>
          {!canWrite && (
            <p className="mt-1 text-xs text-muted-foreground">
              {t('admin.models.readonlyHint')}
            </p>
          )}
        </div>
      </div>

      {renderStats()}

      <div className="min-h-0 flex-1">
        <AdminSectionLayout
          ariaLabel={t('admin.models.view.aria')}
          tabs={viewTabs}
          value={view}
          onChange={setView}
          actions={
            !canWrite ? undefined : view === 'official' ? (
              <Button type="button" size="sm" className="cursor-pointer" onClick={openCreate}>
                <Plus className="size-4" aria-hidden />
                {t('admin.models.add')}
              </Button>
            ) : view === 'classification' && classification ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="cursor-pointer"
                onClick={() => openEdit(classification, 'classification')}
              >
                <Pencil className="size-4" aria-hidden />
                {t('admin.models.classification.edit')}
              </Button>
            ) : undefined
          }
        >
          <div className="flex min-h-0 flex-1 flex-col">
            {view === 'usage' ? (
              <ModelUsagePanel />
            ) : state === 'loading' ? (
              <div className="flex items-center gap-2 rounded-lg border p-4 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" aria-hidden />
                {t('admin.models.loading')}
              </div>
            ) : state === 'error' ? (
              <div className="flex flex-col items-start gap-3 rounded-lg border p-4">
                <p className="text-sm text-muted-foreground">{t('admin.models.loadFailed')}</p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="cursor-pointer"
                  onClick={() => void load()}
                >
                  {t('admin.models.retry')}
                </Button>
              </div>
            ) : view === 'official' ? (
              renderOfficial()
            ) : view === 'classification' ? (
              renderClassification()
            ) : (
              renderPersonal()
            )}
          </div>
        </AdminSectionLayout>
      </div>

      <Sheet open={editorOpen} onOpenChange={setEditorOpen}>
        <SheetContent className="flex w-full flex-col sm:max-w-md">
          <SheetHeader>
            <SheetTitle>
              {editorKind === 'classification'
                ? t(
                    editing
                      ? 'admin.models.classification.editor.editTitle'
                      : 'admin.models.classification.editor.createTitle',
                  )
                : t(editing ? 'admin.models.editor.editTitle' : 'admin.models.editor.createTitle')}
            </SheetTitle>
            <SheetDescription>
              {editorKind === 'classification'
                ? t('admin.models.classification.editor.description')
                : t('admin.models.editor.description')}
            </SheetDescription>
          </SheetHeader>

          <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-2">
            <div className="flex flex-col gap-4">
              <fieldset className="space-y-3 rounded-lg border p-3">
                <legend className="px-1 text-xs font-medium">
                  {t('admin.models.section.access')}
                </legend>
                <div className="space-y-1.5">
                  <Label htmlFor="admin-model-name">{t('admin.models.field.displayName')}</Label>
                  <Input
                    id="admin-model-name"
                    value={form.display_name}
                    onChange={(event) => patchForm({ display_name: event.target.value })}
                    placeholder={t('admin.models.field.displayNamePlaceholder')}
                    maxLength={128}
                    disabled={saving}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="admin-model-provider">
                    {t('admin.models.field.provider')}
                  </Label>
                  <Select
                    value={form.provider}
                    onValueChange={(value) => handleProviderChange(value as ModelProviderKind)}
                  >
                    <SelectTrigger id="admin-model-provider" disabled={saving}>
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
                  <Label htmlFor="admin-model-base-url">{t('admin.models.field.baseUrl')}</Label>
                  <Input
                    id="admin-model-base-url"
                    value={form.base_url}
                    onChange={(event) => patchForm({ base_url: event.target.value })}
                    placeholder={PROVIDER_PRESETS[form.provider]}
                    spellCheck={false}
                    disabled={saving}
                  />
                  <p className="text-xs text-muted-foreground">
                    {t('admin.models.field.baseUrlHint')}
                  </p>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="admin-model-model-name">{t('admin.models.field.modelName')}</Label>
                  <Input
                    id="admin-model-model-name"
                    value={form.model_name}
                    onChange={(event) => patchForm({ model_name: event.target.value })}
                    placeholder={t('admin.models.field.modelNamePlaceholder')}
                    spellCheck={false}
                    disabled={saving}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="admin-model-api-key">{t('admin.models.field.apiKey')}</Label>
                  <Input
                    id="admin-model-api-key"
                    type="password"
                    value={form.api_key}
                    onChange={(event) => patchForm({ api_key: event.target.value })}
                    placeholder={
                      editing?.api_key_hint ?? t('admin.models.field.apiKeyPlaceholder')
                    }
                    autoComplete="off"
                    disabled={saving}
                  />
                  <p className="text-xs text-muted-foreground">
                    {editing
                      ? t('admin.models.field.apiKeyKeepHint')
                      : t('admin.models.field.apiKeyHint')}
                  </p>
                </div>
              </fieldset>

              <fieldset className="space-y-3 rounded-lg border p-3">
                <legend className="px-1 text-xs font-medium">
                  {t('admin.models.section.capability')}
                </legend>
                {editorKind === 'classification' ? (
                  <p className="text-xs text-muted-foreground">
                    {t('admin.models.classification.capabilityHint')}
                  </p>
                ) : (
                  <>
                    <div className="space-y-1.5">
                      <p className="text-xs font-medium">
                        {t('admin.models.field.supportsVision')}
                      </p>
                      <SegmentedControl
                        ariaLabel={t('admin.models.field.supportsVision')}
                        value={form.supports_vision}
                        onChange={(value) => patchForm({ supports_vision: value })}
                        options={[
                          { value: 'auto', label: t('admin.models.vision.auto') },
                          { value: 'true', label: t('admin.models.vision.on') },
                          { value: 'false', label: t('admin.models.vision.off') },
                        ]}
                      />
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-xs font-medium">
                        {t('admin.models.field.supportsTools')}
                      </span>
                      <Switch
                        checked={form.supports_tools}
                        aria-label={t('admin.models.field.supportsTools')}
                        onCheckedChange={(checked) => patchForm({ supports_tools: checked })}
                      />
                    </div>
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-xs font-medium">
                        {t('admin.models.field.supportsThinking')}
                      </span>
                      <Switch
                        checked={form.supports_thinking}
                        aria-label={t('admin.models.field.supportsThinking')}
                        onCheckedChange={(checked) => patchForm({ supports_thinking: checked })}
                      />
                    </div>
                  </>
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-context">
                      {t('admin.models.field.contextWindow')}
                    </Label>
                    <Input
                      id="admin-model-context"
                      inputMode="numeric"
                      value={form.context_window}
                      onChange={(event) =>
                        patchForm({ context_window: event.target.value.replace(/\D/g, '') })
                      }
                      disabled={saving}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-max-output">
                      {t('admin.models.field.maxOutputTokens')}
                    </Label>
                    <Input
                      id="admin-model-max-output"
                      inputMode="numeric"
                      value={form.max_output_tokens}
                      onChange={(event) =>
                        patchForm({ max_output_tokens: event.target.value.replace(/\D/g, '') })
                      }
                      disabled={saving}
                    />
                  </div>
                </div>
              </fieldset>

              <fieldset className="space-y-3 rounded-lg border p-3">
                <legend className="px-1 text-xs font-medium">
                  {t('admin.models.section.params')}
                </legend>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-temperature">
                      {t('admin.models.field.temperature')}
                    </Label>
                    <Input
                      id="admin-model-temperature"
                      inputMode="decimal"
                      value={form.temperature}
                      onChange={(event) => patchForm({ temperature: event.target.value })}
                      placeholder="0.7"
                      disabled={saving}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-credit-multiplier">
                      {t('admin.models.field.creditMultiplier')}
                    </Label>
                    <Input
                      id="admin-model-credit-multiplier"
                      inputMode="decimal"
                      value={form.credit_multiplier}
                      onChange={(event) => patchForm({ credit_multiplier: event.target.value })}
                      placeholder="1"
                      disabled={saving}
                    />
                    <p className="text-xs text-muted-foreground">
                      {t('admin.models.field.creditMultiplierHint')}
                    </p>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-cached-weight">
                      {t('admin.models.field.cachedTokenWeight')}
                    </Label>
                    <Input
                      id="admin-model-cached-weight"
                      inputMode="decimal"
                      value={form.cached_token_weight}
                      onChange={(event) =>
                        patchForm({ cached_token_weight: event.target.value })
                      }
                      disabled={saving}
                    />
                    <p className="text-xs text-muted-foreground">
                      {t('admin.models.field.cachedTokenWeightHint')}
                    </p>
                  </div>
                  {editorKind !== 'classification' && (
                    <>
                      <div className="space-y-1.5">
                        <Label htmlFor="admin-model-thinking-mode">
                          {t('admin.models.field.thinkingMode')}
                        </Label>
                        <Select
                          value={form.thinking_mode}
                          onValueChange={(value) =>
                            patchForm({ thinking_mode: value as AdminForm['thinking_mode'] })
                          }
                        >
                          <SelectTrigger id="admin-model-thinking-mode" disabled={saving}>
                            <span className="truncate">{form.thinking_mode}</span>
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="enabled">
                              {t('admin.models.thinkingMode.enabled')}
                            </SelectItem>
                            <SelectItem value="disabled">
                              {t('admin.models.thinkingMode.disabled')}
                            </SelectItem>
                            <SelectItem value="off">
                              {t('admin.models.thinkingMode.off')}
                            </SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="admin-model-reasoning-effort">
                          {t('admin.models.field.reasoningEffort')}
                        </Label>
                        <Select
                          value={form.reasoning_effort}
                          onValueChange={(value) =>
                            patchForm({
                              reasoning_effort: value as AdminForm['reasoning_effort'],
                            })
                          }
                        >
                          <SelectTrigger id="admin-model-reasoning-effort" disabled={saving}>
                            <span className="truncate">
                              {t(`admin.models.reasoningEffort.${form.reasoning_effort}`)}
                            </span>
                          </SelectTrigger>
                          <SelectContent>
                            {(['low', 'medium', 'high', 'max', 'xhigh'] as const).map(
                              (effort) => (
                                <SelectItem key={effort} value={effort}>
                                  {t(`admin.models.reasoningEffort.${effort}`)}
                                </SelectItem>
                              ),
                            )}
                          </SelectContent>
                        </Select>
                      </div>
                    </>
                  )}
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-max-retries">
                      {t('admin.models.field.maxRetries')}
                    </Label>
                    <Input
                      id="admin-model-max-retries"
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
                    <Label htmlFor="admin-model-timeout">
                      {t('admin.models.field.timeoutSeconds')}
                    </Label>
                    <Input
                      id="admin-model-timeout"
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
                    <Label htmlFor="admin-model-concurrency">
                      {t('admin.models.field.maxConcurrency')}
                    </Label>
                    <Input
                      id="admin-model-concurrency"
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
                {editorKind === 'classification' && (
                  <p className="text-xs text-muted-foreground">
                    {t('admin.models.classification.paramsHint')}
                  </p>
                )}
              </fieldset>

              {editorKind !== 'classification' && (
                <fieldset className="space-y-3 rounded-lg border p-3">
                  <legend className="px-1 text-xs font-medium">
                    {t('admin.models.section.quota')}
                  </legend>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-daily-requests">
                      {t('admin.models.field.dailyRequestLimit')}
                    </Label>
                    <Input
                      id="admin-model-daily-requests"
                      inputMode="numeric"
                      value={form.daily_request_limit}
                      onChange={(event) =>
                        patchForm({ daily_request_limit: event.target.value.replace(/\D/g, '') })
                      }
                      disabled={saving}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="admin-model-daily-tokens">
                      {t('admin.models.field.dailyTokenLimit')}
                    </Label>
                    <Input
                      id="admin-model-daily-tokens"
                      inputMode="numeric"
                      value={form.daily_token_limit}
                      onChange={(event) =>
                        patchForm({ daily_token_limit: event.target.value.replace(/\D/g, '') })
                      }
                      disabled={saving}
                    />
                  </div>
                </div>
                <p className="text-xs text-muted-foreground">
                  {t('admin.models.field.quotaHint')}
                </p>
              </fieldset>
              )}

              {formError && <p className="text-xs text-destructive">{t(formError)}</p>}

              {probe && (
                <div
                  className={cn(
                    'flex items-start gap-2 rounded-md border p-2 text-xs',
                    probe.success
                      ? 'border-success-500/40 bg-success-500/5 text-success-600 dark:text-success-400'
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
                      ? t('admin.models.test.success', { latency: probe.latency_ms })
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
              disabled={!canWrite || testing || saving}
              onClick={() => void handleTest()}
            >
              {testing && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {testing ? t('admin.models.test.running') : t('admin.models.test.action')}
            </Button>
            <Button
              type="button"
              className="cursor-pointer"
              disabled={!canWrite || saving || testing}
              onClick={() => void handleSave()}
            >
              {saving && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {saving ? t('admin.models.saving') : t('admin.models.save')}
            </Button>
          </SheetFooter>
        </SheetContent>
      </Sheet>

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null)
        }}
        title={t('admin.models.deleteTitle')}
        description={t('admin.models.deleteDescription', {
          name: deleteTarget?.display_name ?? '',
        })}
        confirmText={t('admin.models.deleteConfirm')}
        loading={deleting}
        onConfirm={() => void handleDelete()}
      />

      <ConfirmDialog
        open={resetOpen}
        onOpenChange={setResetOpen}
        title={t('admin.models.classification.resetTitle')}
        description={t('admin.models.classification.resetDescription')}
        confirmText={t('admin.models.classification.resetConfirm')}
        loading={resetting}
        onConfirm={() => void handleResetClassification()}
      />
    </div>
  )
}
