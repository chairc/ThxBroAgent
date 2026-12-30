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
 * 系统管理 - 模型目录编辑抽屉
 *
 * 承载官方模型与问题分类模型的编辑表单字段、探测结果提示与测试/保存操作,
 * 状态与请求仍由模型目录组件持有, 本模块只负责抽屉展示与交互回调转发。
 */
import { CheckCircle2, Loader2, XCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'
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
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { AdminLLMModel, ModelProbeResult, ModelProviderKind } from '@/lib/api/types'
import { cn } from '@/lib/utils'

/** 编辑抽屉类型: 官方模型 / 问题分类模型 */
export type EditorKind = 'official' | 'classification'

type VisionState = 'auto' | 'true' | 'false'

/** 编辑抽屉表单(数字用字符串承载, 留空表示使用默认值) */
export type AdminForm = {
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

type ModelCatalogEditorSheetProps = {
  /** 抽屉是否打开 */
  open: boolean
  onOpenChange: (open: boolean) => void
  /** 当前编辑对象类型 */
  kind: EditorKind
  /** 正在编辑的模型(新建时为 null) */
  editing: AdminLLMModel | null
  form: AdminForm
  formError: MessageKey | null
  saving: boolean
  testing: boolean
  probe: ModelProbeResult | null
  canWrite: boolean
  /** 各协议默认接入地址 */
  providerPresets: Record<ModelProviderKind, string>
  /** 可选协议列表 */
  providers: readonly ModelProviderKind[]
  onPatchForm: (patch: Partial<AdminForm>) => void
  onProviderChange: (provider: ModelProviderKind) => void
  onTest: () => void
  onSave: () => void
}

type ModelFormFieldsProps = {
  kind: EditorKind
  editing: AdminLLMModel | null
  form: AdminForm
  saving: boolean
  providerPresets: Record<ModelProviderKind, string>
  providers: readonly ModelProviderKind[]
  onPatchForm: (patch: Partial<AdminForm>) => void
  onProviderChange: (provider: ModelProviderKind) => void
}

/**
 * 编辑抽屉的表单字段区
 *
 * Args:
 *   props: 表单值、字段禁用态与变更回调
 *
 * Returns:
 *   接入、能力、参数与配额四个分组
 */
function ModelFormFields({
  kind,
  editing,
  form,
  saving,
  providerPresets,
  providers,
  onPatchForm,
  onProviderChange,
}: ModelFormFieldsProps) {
  const { t } = useI18n()
  return (
    <>
      <fieldset className="space-y-3 rounded-lg border p-3">
        <legend className="px-1 text-xs font-medium">
          {t('admin.models.section.access')}
        </legend>
        <div className="space-y-1.5">
          <Label htmlFor="admin-model-name">{t('admin.models.field.displayName')}</Label>
          <Input
            id="admin-model-name"
            value={form.display_name}
            onChange={(event) => onPatchForm({ display_name: event.target.value })}
            placeholder={t('admin.models.field.displayNamePlaceholder')}
            maxLength={128}
            disabled={saving}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="admin-model-provider">{t('admin.models.field.provider')}</Label>
          <Select
            value={form.provider}
            onValueChange={(value) => onProviderChange(value as ModelProviderKind)}
          >
            <SelectTrigger id="admin-model-provider" disabled={saving}>
              <span className="truncate">{form.provider}</span>
            </SelectTrigger>
            <SelectContent>
              {providers.map((provider) => (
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
            onChange={(event) => onPatchForm({ base_url: event.target.value })}
            placeholder={providerPresets[form.provider]}
            spellCheck={false}
            disabled={saving}
          />
          <p className="text-xs text-muted-foreground">{t('admin.models.field.baseUrlHint')}</p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="admin-model-model-name">{t('admin.models.field.modelName')}</Label>
          <Input
            id="admin-model-model-name"
            value={form.model_name}
            onChange={(event) => onPatchForm({ model_name: event.target.value })}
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
            onChange={(event) => onPatchForm({ api_key: event.target.value })}
            placeholder={editing?.api_key_hint ?? t('admin.models.field.apiKeyPlaceholder')}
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
        {kind === 'classification' ? (
          <p className="text-xs text-muted-foreground">
            {t('admin.models.classification.capabilityHint')}
          </p>
        ) : (
          <>
            <div className="space-y-1.5">
              <p className="text-xs font-medium">{t('admin.models.field.supportsVision')}</p>
              <SegmentedControl
                ariaLabel={t('admin.models.field.supportsVision')}
                value={form.supports_vision}
                onChange={(value) => onPatchForm({ supports_vision: value })}
                options={[
                  { value: 'auto', label: t('admin.models.vision.auto') },
                  { value: 'true', label: t('admin.models.vision.on') },
                  { value: 'false', label: t('admin.models.vision.off') },
                ]}
              />
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="text-xs font-medium">{t('admin.models.field.supportsTools')}</span>
              <Switch
                checked={form.supports_tools}
                aria-label={t('admin.models.field.supportsTools')}
                onCheckedChange={(checked) => onPatchForm({ supports_tools: checked })}
              />
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="text-xs font-medium">
                {t('admin.models.field.supportsThinking')}
              </span>
              <Switch
                checked={form.supports_thinking}
                aria-label={t('admin.models.field.supportsThinking')}
                onCheckedChange={(checked) => onPatchForm({ supports_thinking: checked })}
              />
            </div>
          </>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="admin-model-context">{t('admin.models.field.contextWindow')}</Label>
            <Input
              id="admin-model-context"
              inputMode="numeric"
              value={form.context_window}
              onChange={(event) =>
                onPatchForm({ context_window: event.target.value.replace(/\D/g, '') })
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
                onPatchForm({ max_output_tokens: event.target.value.replace(/\D/g, '') })
              }
              disabled={saving}
            />
          </div>
        </div>
      </fieldset>

      <fieldset className="space-y-3 rounded-lg border p-3">
        <legend className="px-1 text-xs font-medium">{t('admin.models.section.params')}</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="admin-model-temperature">
              {t('admin.models.field.temperature')}
            </Label>
            <Input
              id="admin-model-temperature"
              inputMode="decimal"
              value={form.temperature}
              onChange={(event) => onPatchForm({ temperature: event.target.value })}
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
              onChange={(event) => onPatchForm({ credit_multiplier: event.target.value })}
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
              onChange={(event) => onPatchForm({ cached_token_weight: event.target.value })}
              disabled={saving}
            />
            <p className="text-xs text-muted-foreground">
              {t('admin.models.field.cachedTokenWeightHint')}
            </p>
          </div>
          {kind !== 'classification' && (
            <>
              <div className="space-y-1.5">
                <Label htmlFor="admin-model-thinking-mode">
                  {t('admin.models.field.thinkingMode')}
                </Label>
                <Select
                  value={form.thinking_mode}
                  onValueChange={(value) =>
                    onPatchForm({ thinking_mode: value as AdminForm['thinking_mode'] })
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
                    <SelectItem value="off">{t('admin.models.thinkingMode.off')}</SelectItem>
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
                    onPatchForm({ reasoning_effort: value as AdminForm['reasoning_effort'] })
                  }
                >
                  <SelectTrigger id="admin-model-reasoning-effort" disabled={saving}>
                    <span className="truncate">
                      {t(`admin.models.reasoningEffort.${form.reasoning_effort}`)}
                    </span>
                  </SelectTrigger>
                  <SelectContent>
                    {(['low', 'medium', 'high', 'max', 'xhigh'] as const).map((effort) => (
                      <SelectItem key={effort} value={effort}>
                        {t(`admin.models.reasoningEffort.${effort}`)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="admin-model-max-retries">{t('admin.models.field.maxRetries')}</Label>
            <Input
              id="admin-model-max-retries"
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
            <Label htmlFor="admin-model-timeout">{t('admin.models.field.timeoutSeconds')}</Label>
            <Input
              id="admin-model-timeout"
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
            <Label htmlFor="admin-model-concurrency">
              {t('admin.models.field.maxConcurrency')}
            </Label>
            <Input
              id="admin-model-concurrency"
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
        {kind === 'classification' && (
          <p className="text-xs text-muted-foreground">
            {t('admin.models.classification.paramsHint')}
          </p>
        )}
      </fieldset>

      {kind !== 'classification' && (
        <fieldset className="space-y-3 rounded-lg border p-3">
          <legend className="px-1 text-xs font-medium">{t('admin.models.section.quota')}</legend>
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
                  onPatchForm({ daily_request_limit: event.target.value.replace(/\D/g, '') })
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
                  onPatchForm({ daily_token_limit: event.target.value.replace(/\D/g, '') })
                }
                disabled={saving}
              />
            </div>
          </div>
          <p className="text-xs text-muted-foreground">{t('admin.models.field.quotaHint')}</p>
        </fieldset>
      )}
    </>
  )
}

/**
 * 模型连接测试结果提示条
 *
 * Args:
 *   props: 最近一次探测结果
 *
 * Returns:
 *   成功/失败着色的提示条
 */
function ProbeBanner({ probe }: { probe: ModelProbeResult }) {
  const { t } = useI18n()
  return (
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
  )
}

/**
 * 模型目录编辑抽屉
 *
 * Args:
 *   props: 抽屉开关、表单状态、权限与交互回调
 *
 * Returns:
 *   带表单字段与测试/保存操作按钮的侧边抽屉
 */
export function ModelCatalogEditorSheet({
  open,
  onOpenChange,
  kind,
  editing,
  form,
  formError,
  saving,
  testing,
  probe,
  canWrite,
  providerPresets,
  providers,
  onPatchForm,
  onProviderChange,
  onTest,
  onSave,
}: ModelCatalogEditorSheetProps) {
  const { t } = useI18n()
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="flex w-full flex-col sm:max-w-md">
        <SheetHeader>
          <SheetTitle>
            {kind === 'classification'
              ? t(
                  editing
                    ? 'admin.models.classification.editor.editTitle'
                    : 'admin.models.classification.editor.createTitle',
                )
              : t(editing ? 'admin.models.editor.editTitle' : 'admin.models.editor.createTitle')}
          </SheetTitle>
          <SheetDescription>
            {kind === 'classification'
              ? t('admin.models.classification.editor.description')
              : t('admin.models.editor.description')}
          </SheetDescription>
        </SheetHeader>

        <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-2">
          <div className="flex flex-col gap-4">
            <ModelFormFields
              kind={kind}
              editing={editing}
              form={form}
              saving={saving}
              providerPresets={providerPresets}
              providers={providers}
              onPatchForm={onPatchForm}
              onProviderChange={onProviderChange}
            />

            {formError && <p className="text-xs text-destructive">{t(formError)}</p>}

            {probe && <ProbeBanner probe={probe} />}
          </div>
        </div>

        <SheetFooter className="flex-row justify-between gap-2 border-t">
          <Button
            type="button"
            variant="outline"
            className="cursor-pointer"
            disabled={!canWrite || testing || saving}
            onClick={onTest}
          >
            {testing && <Loader2 className="size-4 animate-spin" aria-hidden />}
            {testing ? t('admin.models.test.running') : t('admin.models.test.action')}
          </Button>
          <Button
            type="button"
            className="cursor-pointer"
            disabled={!canWrite || saving || testing}
            onClick={onSave}
          >
            {saving && <Loader2 className="size-4 animate-spin" aria-hidden />}
            {saving ? t('admin.models.saving') : t('admin.models.save')}
          </Button>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
