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
import { AlertTriangle, Cpu, Loader2, Pencil, Plus, Star, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Switch } from '@/components/ui/switch'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import {
  CustomModelEditor,
  EMPTY_FORM,
  formFromModel,
  toPayload,
  validateForm,
  type ModelForm,
} from '@/components/settings/panel-custom-model-editor'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { useModelFavorites } from '@/hooks/use-model-favorites'
import type { MessageKey } from '@/i18n/types'
import { cn } from '@/lib/utils'
import { modelApi } from '@/lib/api'
import {
  DEFAULT_MODEL_CONTEXT_WINDOW as DEFAULT_CONTEXT_WINDOW,
  MODEL_PROVIDER_PRESETS as PROVIDER_PRESETS,
} from '@/lib/api/models'
import { notifyModelCatalogChanged } from '@/lib/chat/model-selection'
import type {
  ChatModelOption,
  ModelProbeResult,
  ModelProviderKind,
  PersonalLLMModel,
} from '@/lib/api/types'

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
                    <p className="truncate font-mono text-xs text-muted-foreground">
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
                            className="cursor-pointer text-xs font-medium text-primary hover:underline disabled:cursor-not-allowed disabled:opacity-50"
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
                      <p className="mt-1 flex flex-wrap gap-x-2 gap-y-1 text-xs text-muted-foreground">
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
                        <p className="mt-1 flex items-start gap-1 text-xs text-destructive">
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
                        className={cn('cursor-pointer', favoriteSet.has(model.id) && 'text-warning-500')}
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

      <CustomModelEditor
        open={editorOpen}
        onOpenChange={setEditorOpen}
        editing={editing}
        form={form}
        onPatchForm={patchForm}
        onProviderChange={handleProviderChange}
        formError={formError}
        saving={saving}
        testing={testing}
        probe={probe}
        onTest={() => void handleTest()}
        onSave={() => void handleSave()}
      />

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
