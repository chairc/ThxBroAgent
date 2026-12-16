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
 * 设置面板: 个性化(ThxBro 回复风格与人设)
 *
 * 两项服务端偏好: 回复语气(5 档)与人设(4 套预设 / 自定义文本)。
 * 保存后按用户持久化, 下一轮对话生效; 默认值(默认语气 + 不使用人设)等价于
 * 改动前行为, 服务端不注入任何风格提示。未登录时只给登录入口。
 */
import { useEffect, useMemo, useState } from 'react'
import { useRouter } from 'next/navigation'
import { Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { SegmentedControl } from '@/components/ui/segmented-control'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { SettingsPanelShell } from '@/components/settings/panel-shell'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { useAuth } from '@/providers/auth-provider'
import { userSettingsApi } from '@/lib/api'
import type {
  AssistantPersonaPreset,
  AssistantStyleSettings,
  AssistantTone,
} from '@/lib/api/types'
import {
  ASSISTANT_PERSONA_PRESETS,
  ASSISTANT_TONES,
  DEFAULT_ASSISTANT_STYLE,
  PERSONA_TEXT_MAX,
  isAssistantPersonaPreset,
  isSameAssistantStyle,
  normalizeAssistantStyle,
} from '@/lib/ui/assistant-style'
import { deferTask } from '@/lib/ui/defer'

/** 语气档位文案键 */
const TONE_LABEL_KEYS: Record<AssistantTone, MessageKey> = {
  default: 'settings.personalization.tone.default',
  concise: 'settings.personalization.tone.concise',
  professional: 'settings.personalization.tone.professional',
  warm: 'settings.personalization.tone.warm',
  humorous: 'settings.personalization.tone.humorous',
}

/** 语气档位说明键 */
const TONE_HINT_KEYS: Record<AssistantTone, MessageKey> = {
  default: 'settings.personalization.tone.defaultHint',
  concise: 'settings.personalization.tone.conciseHint',
  professional: 'settings.personalization.tone.professionalHint',
  warm: 'settings.personalization.tone.warmHint',
  humorous: 'settings.personalization.tone.humorousHint',
}

/** 人设预设文案键 */
const PERSONA_LABEL_KEYS: Record<AssistantPersonaPreset, MessageKey> = {
  none: 'settings.personalization.persona.none',
  general: 'settings.personalization.persona.general',
  engineer: 'settings.personalization.persona.engineer',
  teacher: 'settings.personalization.persona.teacher',
  buddy: 'settings.personalization.persona.buddy',
  custom: 'settings.personalization.persona.custom',
}

export function PanelPersonalization({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n()
  const router = useRouter()
  const { isAuthenticated } = useAuth()
  const [saved, setSaved] = useState<AssistantStyleSettings>(DEFAULT_ASSISTANT_STYLE)
  const [draft, setDraft] = useState<AssistantStyleSettings>(DEFAULT_ASSISTANT_STYLE)
  const [loadState, setLoadState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [saving, setSaving] = useState(false)
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    if (!isAuthenticated) return
    let cancelled = false
    deferTask(async () => {
      setLoadState('loading')
      try {
        const data = await userSettingsApi.getAssistantStyle()
        if (cancelled) return
        const style = normalizeAssistantStyle(data)
        setSaved(style)
        setDraft(style)
        setLoadState('ready')
      } catch {
        if (cancelled) return
        setLoadState('error')
      }
    })
    return () => {
      cancelled = true
    }
  }, [isAuthenticated, reloadToken])

  const dirty = useMemo(() => !isSameAssistantStyle(draft, saved), [draft, saved])

  if (!isAuthenticated) {
    return (
      <SettingsPanelShell
        titleKey="settings.personalization.title"
        descriptionKey="settings.personalization.description"
      >
        <div className="flex flex-col items-start gap-3 rounded-lg border p-4">
          <p className="text-sm text-muted-foreground">{t('settings.profile.signedOut')}</p>
          <Button
            type="button"
            size="sm"
            onClick={() => {
              onNavigate?.()
              router.push('/login')
            }}
          >
            {t('settings.profile.signIn')}
          </Button>
        </div>
      </SettingsPanelShell>
    )
  }

  /** 保存当前草稿(自定义文本仅在 custom 预设下提交) */
  const save = async (next: AssistantStyleSettings) => {
    if (saving) return
    setSaving(true)
    try {
      const data = await userSettingsApi.updateAssistantStyle({
        tone: next.tone,
        persona_preset: next.persona_preset,
        persona_text: next.persona_preset === 'custom' ? next.persona_text : '',
      })
      const style = normalizeAssistantStyle(data)
      setSaved(style)
      setDraft(style)
      toast.success(t('settings.personalization.saved'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('settings.personalization.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const actions = (
    <div className="flex flex-wrap items-center gap-2">
      <Button
        type="button"
        size="sm"
        className="cursor-pointer"
        disabled={!dirty || saving}
        onClick={() => void save(draft)}
      >
        {saving ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
        {saving ? t('settings.personalization.saving') : t('settings.personalization.save')}
      </Button>
      <Button
        type="button"
        size="sm"
        variant="outline"
        className="cursor-pointer"
        disabled={saving || isSameAssistantStyle(draft, DEFAULT_ASSISTANT_STYLE)}
        onClick={() => {
          setDraft(DEFAULT_ASSISTANT_STYLE)
          void save(DEFAULT_ASSISTANT_STYLE)
        }}
      >
        {t('settings.personalization.reset')}
      </Button>
    </div>
  )

  if (loadState === 'loading') {
    return (
      <SettingsPanelShell
        titleKey="settings.personalization.title"
        descriptionKey="settings.personalization.description"
      >
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {t('settings.personalization.loading')}
        </div>
      </SettingsPanelShell>
    )
  }

  if (loadState === 'error') {
    return (
      <SettingsPanelShell
        titleKey="settings.personalization.title"
        descriptionKey="settings.personalization.description"
      >
        <div className="flex flex-col items-start gap-3 rounded-lg border p-4">
          <p className="text-sm text-muted-foreground">
            {t('settings.personalization.loadFailed')}
          </p>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="cursor-pointer"
            onClick={() => setReloadToken((value) => value + 1)}
          >
            {t('settings.personalization.retry')}
          </Button>
        </div>
      </SettingsPanelShell>
    )
  }

  return (
    <SettingsPanelShell
      titleKey="settings.personalization.title"
      descriptionKey="settings.personalization.description"
    >
      <div className="flex flex-col gap-3">
        <div className="flex flex-col gap-2 rounded-lg border px-4 py-3">
          <span className="text-sm">{t('settings.personalization.tone')}</span>
          <SegmentedControl<AssistantTone>
            ariaLabel={t('settings.personalization.tone')}
            value={draft.tone}
            onChange={(tone) => setDraft((current) => ({ ...current, tone }))}
            options={ASSISTANT_TONES.map((tone) => ({
              value: tone,
              label: t(TONE_LABEL_KEYS[tone]),
            }))}
          />
          <p className="text-xs text-muted-foreground">{t(TONE_HINT_KEYS[draft.tone])}</p>
        </div>

        <div className="flex flex-col gap-2 rounded-lg border px-4 py-3">
          <Label htmlFor="personalization-persona">{t('settings.personalization.persona')}</Label>
          <Select
            value={draft.persona_preset}
            onValueChange={(value) => {
              if (!isAssistantPersonaPreset(value)) return
              setDraft((current) => ({ ...current, persona_preset: value }))
            }}
          >
            <SelectTrigger id="personalization-persona" className="h-9">
              <SelectValue placeholder={t(PERSONA_LABEL_KEYS[draft.persona_preset])} />
            </SelectTrigger>
            <SelectContent>
              {ASSISTANT_PERSONA_PRESETS.map((preset) => (
                <SelectItem key={preset} value={preset}>
                  {t(PERSONA_LABEL_KEYS[preset])}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            {t('settings.personalization.personaHint')}
          </p>

          {draft.persona_preset === 'custom' && (
            <div className="mt-1 flex flex-col gap-1.5">
              <Label htmlFor="personalization-persona-text">
                {t('settings.personalization.customText')}
              </Label>
              <Textarea
                id="personalization-persona-text"
                value={draft.persona_text}
                maxLength={PERSONA_TEXT_MAX}
                rows={4}
                placeholder={t('settings.personalization.customTextPlaceholder')}
                onChange={(event) =>
                  setDraft((current) => ({ ...current, persona_text: event.target.value }))
                }
              />
              <span className="self-end text-xs text-muted-foreground">
                {t('settings.personalization.customTextCounter', {
                  count: draft.persona_text.length,
                  max: PERSONA_TEXT_MAX,
                })}
              </span>
            </div>
          )}
        </div>

        <p className="text-xs text-muted-foreground">{t('settings.personalization.note')}</p>
        {actions}
      </div>
    </SettingsPanelShell>
  )
}
