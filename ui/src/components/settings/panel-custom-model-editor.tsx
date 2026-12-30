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
 * 设置面板: 自定义模型编辑抽屉
 *
 * 承载个人模型编辑表单的状态模型(回填/请求体转换/必填校验)与右侧抽屉 UI,
 * 由 panel-custom-model.tsx 组合使用; 协议预设与默认 token 常量复用 lib/api/models。
 */
import { CheckCircle2, Loader2, XCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'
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
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { cn } from '@/lib/utils'
import {
  DEFAULT_MODEL_CONTEXT_WINDOW as DEFAULT_CONTEXT_WINDOW,
  DEFAULT_MODEL_MAX_OUTPUT_TOKENS as DEFAULT_MAX_OUTPUT_TOKENS,
  MODEL_PROVIDER_PRESETS as PROVIDER_PRESETS,
  MODEL_PROVIDERS as PROVIDERS,
} from '@/lib/api/models'
import type {
  ModelParams,
  ModelProbeResult,
  ModelProviderKind,
  PersonalLLMModel,
  PersonalLLMModelPayload,
} from '@/lib/api/types'

/** 视觉能力三态的可选值 */
type VisionState = 'auto' | 'true' | 'false'

/** 编辑抽屉表单(数字与参数用字符串承载, 便于留空表示"用默认值") */
export type ModelForm = {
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

export const EMPTY_FORM: ModelForm = {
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
export function formFromModel(model: PersonalLLMModel): ModelForm {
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
export function toPayload(form: ModelForm, editing: PersonalLLMModel | null): PersonalLLMModelPayload {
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
export function validateForm(form: ModelForm, editing: PersonalLLMModel | null): MessageKey | null {
  if (!form.display_name.trim()) return 'settings.customModel.error.nameRequired'
  if (!form.base_url.trim()) return 'settings.customModel.error.baseUrlRequired'
  if (!form.model_name.trim()) return 'settings.customModel.error.modelNameRequired'
  // 更新时留空表示保持原密钥, 新建时必须填写
  if (!editing && !form.api_key.trim()) return 'settings.customModel.error.apiKeyRequired'
  return null
}

/** 编辑抽屉受控属性 */
type CustomModelEditorProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  editing: PersonalLLMModel | null
  form: ModelForm
  onPatchForm: (patch: Partial<ModelForm>) => void
  onProviderChange: (provider: ModelProviderKind) => void
  formError: MessageKey | null
  saving: boolean
  testing: boolean
  probe: ModelProbeResult | null
  onTest: () => void
  onSave: () => void
}

/**
 * 渲染个人模型编辑抽屉
 *
 * Args:
 *   props: 抽屉开关、表单值、状态与操作回调
 *
 * Returns:
 *   右侧编辑抽屉
 */
export function CustomModelEditor({
  open,
  onOpenChange,
  editing,
  form,
  onPatchForm,
  onProviderChange,
  formError,
  saving,
  testing,
  probe,
  onTest,
  onSave,
}: CustomModelEditorProps) {
  const { t } = useI18n()
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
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
                onChange={(event) => onPatchForm({ display_name: event.target.value })}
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
                onValueChange={(value) => onProviderChange(value as ModelProviderKind)}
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
                onChange={(event) => onPatchForm({ base_url: event.target.value })}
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
                onChange={(event) => onPatchForm({ model_name: event.target.value })}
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
                onChange={(event) => onPatchForm({ api_key: event.target.value })}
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
                  onChange={(value) => onPatchForm({ supports_vision: value })}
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
                  onCheckedChange={(checked) => onPatchForm({ supports_tools: checked })}
                />
              </div>
              <div className="flex items-center justify-between gap-3">
                <span className="text-xs font-medium">
                  {t('settings.customModel.field.supportsThinking')}
                </span>
                <Switch
                  checked={form.supports_thinking}
                  aria-label={t('settings.customModel.field.supportsThinking')}
                  onCheckedChange={(checked) => onPatchForm({ supports_thinking: checked })}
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
                      onPatchForm({ context_window: event.target.value.replace(/\D/g, '') })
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
                      onPatchForm({ max_output_tokens: event.target.value.replace(/\D/g, '') })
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
                    onPatchForm({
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
                      onChange={(event) => onPatchForm({ temperature: event.target.value })}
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
                        onPatchForm({ thinking_mode: value as ModelForm['thinking_mode'] })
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
                        onPatchForm({ max_retries: event.target.value.replace(/\D/g, '') })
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
                        onPatchForm({ timeout_seconds: event.target.value.replace(/\D/g, '') })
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
                        onPatchForm({ max_concurrency: event.target.value.replace(/\D/g, '') })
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
            onClick={onTest}
          >
            {testing && <Loader2 className="size-4 animate-spin" aria-hidden />}
            {testing ? t('settings.customModel.test.running') : t('settings.customModel.test.action')}
          </Button>
          <Button
            type="button"
            className="cursor-pointer"
            disabled={saving || testing}
            onClick={onSave}
          >
            {saving && <Loader2 className="size-4 animate-spin" aria-hidden />}
            {saving ? t('settings.customModel.saving') : t('settings.customModel.save')}
          </Button>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
