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
 * 系统管理 - 通用配置标签页表单面板
 *
 * 承载平台品牌、侧边栏、登录/注册方式、SMTP 与 Agent 配置的表单展示,
 * 状态与请求仍由通用配置组件持有, 本模块只负责按当前标签页渲染表单与转发交互回调。
 */
import type { ChangeEvent, CSSProperties } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { SegmentedControl } from '@/components/ui/segmented-control'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import type { AgentConfig, AuthConfig, EmailConfig } from '@/lib/api/types'
import type {
  AppHeaderMode,
  LoginBrandLine,
  LoginBrandLineStyle,
  UiSettings,
} from '@/lib/api'
import { cn } from '@/lib/utils'
import { ThirdPartyLoginManagement } from './third-party-login'

/** 通用配置左侧标签页 */
export type GeneralConfigTabKey = 'brand' | 'nav' | 'auth' | 'email' | 'agent'

/** 侧边栏标题样式选项 */
const HEADER_MODE_OPTIONS: { value: AppHeaderMode; labelKey: MessageKey }[] = [
  { value: 'icon', labelKey: 'admin.system.brand.headerModeIcon' },
  { value: 'banner', labelKey: 'admin.system.brand.headerModeBanner' },
]

/** 可上传的图片字段(LOGO/Banner 的浅色与深色版本) */
export type BrandImageKey = 'app_logo' | 'app_logo_dark' | 'app_banner' | 'app_banner_dark'

/** 登录页标语行样式选项与展示名 */
const LOGIN_LINE_STYLE_OPTIONS: { value: LoginBrandLineStyle; labelKey: MessageKey }[] = [
  { value: 'default', labelKey: 'admin.system.brand.lineStyleDefault' },
  { value: 'subtle', labelKey: 'admin.system.brand.lineStyleSubtle' },
  { value: 'accent', labelKey: 'admin.system.brand.lineStyleAccent' },
]

/** 登录页标语最大行数(与后端校验一致) */
export const LOGIN_BRAND_LINES_MAX = 6

/** 第三方登录联系方式要求选项 */
const CONTACT_REQUIREMENT_OPTIONS: {
  value: NonNullable<AuthConfig['third_party_contact_requirement']>
  labelKey: MessageKey
  disabled?: boolean
}[] = [
  { value: 'none', labelKey: 'admin.system.auth.contactNone' },
  { value: 'email', labelKey: 'admin.system.auth.contactEmail' },
  { value: 'phone', labelKey: 'admin.system.auth.contactPhone', disabled: true },
  { value: 'phone_or_email', labelKey: 'admin.system.auth.contactEither', disabled: true },
]

/** 对话提炼为技能的模式 */
type SkillExtractionMode = 'off' | 'auto' | 'manual'

const SKILL_EXTRACTION_OPTIONS: { value: SkillExtractionMode; labelKey: MessageKey }[] = [
  { value: 'off', labelKey: 'admin.system.agent.skillExtractionOff' },
  { value: 'auto', labelKey: 'admin.system.agent.skillExtractionAuto' },
  { value: 'manual', labelKey: 'admin.system.agent.skillExtractionManual' },
]

const SKILL_EXTRACTION_HINTS: Record<SkillExtractionMode, MessageKey> = {
  off: 'admin.system.agent.skillExtractionOffHint',
  auto: 'admin.system.agent.skillExtractionAutoHint',
  manual: 'admin.system.agent.skillExtractionManualHint',
}

/** 登录方式开关字段 */
export type AuthToggleField =
  | 'sso_enabled'
  | 'phone_login_enabled'
  | 'email_login_enabled'
  | 'third_party_enabled'
  | 'registration_enabled'
  | 'email_registration_enabled'
  | 'third_party_registration_enabled'

/**
 * 侧边栏显隐开关
 *
 * 分组与左侧面板(工作区 / 协作 / 更多)保持一致, 仅顶层入口可开关;
 * 无 toggle 的条目为常驻入口。
 */
export type NavToggle = keyof Omit<UiSettings['nav'], 'more_items'>

/** 侧边栏显示分组(与 left-panel 的新结构一一对应; 无 toggle 的条目为常驻入口) */
const NAV_GROUPS: {
  titleKey: MessageKey
  items: { labelKey: MessageKey; descKey: MessageKey; toggle?: NavToggle }[]
}[] = [
  {
    titleKey: 'admin.system.nav.group.workspace',
    items: [
      {
        labelKey: 'admin.system.nav.newTask',
        descKey: 'admin.system.nav.newTaskDesc',
      },
      {
        labelKey: 'admin.system.nav.automation',
        descKey: 'admin.system.nav.automationDesc',
      },
      {
        labelKey: 'admin.system.nav.knowledge',
        descKey: 'admin.system.nav.knowledgeDesc',
        toggle: 'knowledge',
      },
      {
        labelKey: 'admin.system.nav.skills',
        descKey: 'admin.system.nav.skillsDesc',
        toggle: 'skills',
      },
    ],
  },
  {
    titleKey: 'admin.system.nav.group.collaboration',
    items: [
      {
        labelKey: 'admin.system.nav.botGroups',
        descKey: 'admin.system.nav.botGroupsDesc',
      },
      {
        labelKey: 'admin.system.nav.myServices',
        descKey: 'admin.system.nav.myServicesDesc',
      },
    ],
  },
  {
    titleKey: 'admin.system.nav.group.more',
    items: [
      {
        labelKey: 'admin.system.nav.moreEntry',
        descKey: 'admin.system.nav.moreEntryDesc',
        toggle: 'more',
      },
      {
        labelKey: 'admin.system.nav.plugins',
        descKey: 'admin.system.nav.pluginsDesc',
        toggle: 'plugins',
      },
    ],
  },
]

type BrandSettingsPanelProps = {
  /** 平台品牌与侧边栏当前配置 */
  brand: UiSettings
  /** 品牌配置是否正在保存 */
  savingBrand: boolean
  /** 列表动效开关 */
  motionEnabled: boolean
  /** 图片选择器当前文件名(本地化展示) */
  imageFileNames: Partial<Record<BrandImageKey, string>>
  onUpdateBrandField: (key: 'app_name' | 'app_nickname' | 'app_creator', value: string) => void
  onUpdateHeaderMode: (value: AppHeaderMode) => void
  onAddBrandLine: () => void
  onUpdateBrandLine: (index: number, patch: Partial<LoginBrandLine>) => void
  onRemoveBrandLine: (index: number) => void
  onPickImage: (key: BrandImageKey) => void
  onRegisterImageInput: (key: BrandImageKey, element: HTMLInputElement | null) => void
  onImageChange: (
    key: BrandImageKey,
    label: string
  ) => (event: ChangeEvent<HTMLInputElement>) => void
  onClearBrandImage: (key: BrandImageKey) => void
  onSave: () => void
}

/**
 * 平台品牌配置表单
 *
 * Args:
 *   props: 品牌配置、图片选择器状态与交互回调
 */
function BrandSettingsPanel({
  brand,
  savingBrand,
  motionEnabled,
  imageFileNames,
  onUpdateBrandField,
  onUpdateHeaderMode,
  onAddBrandLine,
  onUpdateBrandLine,
  onRemoveBrandLine,
  onPickImage,
  onRegisterImageInput,
  onImageChange,
  onClearBrandImage,
  onSave,
}: BrandSettingsPanelProps) {
  const { t } = useI18n()

  /** 图片配置行(LOGO/Banner 的浅色与深色版本共用): 预览 + 上传 + 清除 */
  const renderImagePicker = (key: BrandImageKey, label: string, hint: string, variant: 'logo' | 'banner') => {
    const value = brand[key] ?? ''
    return (
      <div className="space-y-2">
        <Label>{label}</Label>
        <div className="flex items-center gap-4">
          {value ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={value}
              alt={t('admin.system.brand.imagePreview', { label })}
              className={`shrink-0 border ${
                variant === 'logo'
                  ? 'size-14 rounded-xl object-cover'
                  : 'h-14 w-auto max-w-[240px] rounded-lg object-contain'
              }`}
            />
          ) : (
            <div
              className={`flex shrink-0 items-center justify-center border text-xs text-muted-foreground ${
                variant === 'logo' ? 'size-14 rounded-xl' : 'h-14 w-40 rounded-lg'
              }`}
            >
              {t('admin.system.brand.notUploaded')}
            </div>
          )}
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              className="cursor-pointer"
              onClick={() => onPickImage(key)}
            >
              {t('admin.system.brand.chooseImage')}
            </Button>
            <span className="max-w-[160px] truncate text-xs text-muted-foreground">
              {imageFileNames[key] ?? t('admin.system.brand.noFileChosen')}
            </span>
            <input
              ref={(element) => onRegisterImageInput(key, element)}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={onImageChange(key, label)}
            />
            {value && (
              <Button
                variant="ghost"
                className="cursor-pointer"
                onClick={() => onClearBrandImage(key)}
              >
                {t('admin.system.brand.clear')}
              </Button>
            )}
          </div>
        </div>
        <p className="text-xs text-muted-foreground">{hint}</p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="space-y-4 rounded-lg border p-6">
        <div className="space-y-1.5">
          <Label htmlFor="platform-name">{t('admin.system.brand.name')}</Label>
          <Input
            id="platform-name"
            value={brand.app_name}
            maxLength={64}
            onChange={(e) => onUpdateBrandField('app_name', e.target.value)}
            placeholder={t('admin.system.brand.namePlaceholder')}
          />
          <p className="text-xs text-muted-foreground">
            {t('admin.system.brand.nameHint')}
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="agent-nickname">{t('admin.system.brand.nickname')}</Label>
          <Input
            id="agent-nickname"
            value={brand.app_nickname}
            maxLength={64}
            onChange={(e) => onUpdateBrandField('app_nickname', e.target.value)}
            placeholder={t('admin.system.brand.nicknamePlaceholder')}
          />
          <p className="text-xs text-muted-foreground">
            {t('admin.system.brand.nicknameHint')}
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="platform-creator">{t('admin.system.brand.creator')}</Label>
          <Input
            id="platform-creator"
            value={brand.app_creator}
            maxLength={64}
            onChange={(e) => onUpdateBrandField('app_creator', e.target.value)}
            placeholder={t('admin.system.brand.creatorPlaceholder')}
          />
          <p className="text-xs text-muted-foreground">{t('admin.system.brand.creatorHint')}</p>
        </div>

        {renderImagePicker(
          'app_logo',
          t('admin.system.brand.logoLight'),
          t('admin.system.brand.logoLightHint'),
          'logo'
        )}

        {renderImagePicker(
          'app_logo_dark',
          t('admin.system.brand.logoDark'),
          t('admin.system.brand.logoDarkHint'),
          'logo'
        )}

        <div className="space-y-3 border-t pt-4">
          <div className="space-y-1">
            <Label>{t('admin.system.brand.loginLines')}</Label>
            <p className="text-xs text-muted-foreground">
              {t('admin.system.brand.loginLinesHint', { max: LOGIN_BRAND_LINES_MAX })}
            </p>
          </div>

          <div className={cn('space-y-2', motionEnabled && 'motion-fade-up')}>
            {brand.login_brand_lines.map((line, index) => (
              <div
                key={index}
                className={cn('flex items-center gap-2', motionEnabled && 'motion-list-item')}
                style={
                  motionEnabled
                    ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                    : undefined
                }
              >
                <Input
                  value={line.text}
                  maxLength={200}
                  placeholder={t('admin.system.brand.loginLinePlaceholder')}
                  onChange={(e) => onUpdateBrandLine(index, { text: e.target.value })}
                  className="flex-1"
                />
                <Select
                  value={line.style}
                  onValueChange={(value) =>
                    onUpdateBrandLine(index, { style: value as LoginBrandLineStyle })
                  }
                >
                  <SelectTrigger className="w-[110px]">
                    <SelectValue
                      placeholder={t(
                        LOGIN_LINE_STYLE_OPTIONS.find((o) => o.value === line.style)?.labelKey ??
                          'admin.system.brand.lineStylePlaceholder',
                      )}
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {LOGIN_LINE_STYLE_OPTIONS.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {t(option.labelKey)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Button
                  variant="ghost"
                  onClick={() => onRemoveBrandLine(index)}
                  disabled={brand.login_brand_lines.length <= 1}
                >
                  {t('common.delete')}
                </Button>
              </div>
            ))}
          </div>

          <Button
            variant="outline"
            onClick={onAddBrandLine}
            disabled={brand.login_brand_lines.length >= LOGIN_BRAND_LINES_MAX}
          >
            {t('admin.system.brand.addLine')}
          </Button>
        </div>

        <div className="space-y-2 border-t pt-4">
          <Label>{t('admin.system.brand.headerMode')}</Label>
          <SegmentedControl
            options={HEADER_MODE_OPTIONS.map((option) => ({
              value: option.value,
              label: t(option.labelKey),
            }))}
            value={brand.app_header_mode}
            onChange={onUpdateHeaderMode}
            ariaLabel={t('admin.system.brand.headerMode')}
          />
          <p className="text-xs text-muted-foreground">
            {brand.app_header_mode === 'banner'
              ? t('admin.system.brand.headerModeBannerHint')
              : t('admin.system.brand.headerModeIconHint')}
          </p>
        </div>

        {brand.app_header_mode === 'banner' && (
          <div className="space-y-4 border-t pt-4">
            {renderImagePicker(
              'app_banner',
              t('admin.system.brand.bannerLight'),
              t('admin.system.brand.bannerLightHint'),
              'banner'
            )}

            {renderImagePicker(
              'app_banner_dark',
              t('admin.system.brand.bannerDark'),
              t('admin.system.brand.bannerDarkHint'),
              'banner'
            )}
          </div>
        )}
      </div>

      <div className="flex justify-end">
        <Button onClick={onSave} disabled={savingBrand}>
          {savingBrand
            ? t('admin.system.saving')
            : t('admin.system.brand.save')}
        </Button>
      </div>
    </div>
  )
}

type NavSettingsPanelProps = {
  /** 平台品牌与侧边栏当前配置 */
  brand: UiSettings
  /** 品牌配置是否正在保存 */
  savingBrand: boolean
  /** 列表动效开关 */
  motionEnabled: boolean
  onToggleNav: (key: NavToggle, value: boolean) => void
  onSave: () => void
}

/**
 * 侧边栏显隐配置表单
 *
 * Args:
 *   props: 侧边栏配置、动效开关与交互回调
 */
function NavSettingsPanel({
  brand,
  savingBrand,
  motionEnabled,
  onToggleNav,
  onSave,
}: NavSettingsPanelProps) {
  const { t } = useI18n()

  return (
    <div className="space-y-4">
      <div className={cn('space-y-6 rounded-lg border p-6', motionEnabled && 'motion-fade-up')}>
        {NAV_GROUPS.map((group) => (
          <div key={group.titleKey} className="space-y-4">
            <h4 className="text-xs font-medium tracking-wide text-muted-foreground">
              {t(group.titleKey)}
            </h4>
            {group.items.map((item, index) => {
              const toggle = item.toggle
              return (
                <div
                  key={item.labelKey}
                  className={cn('flex items-start justify-between gap-4', motionEnabled && 'motion-list-item')}
                  style={
                    motionEnabled
                      ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
                      : undefined
                  }
                >
                  <div className="space-y-1">
                    <Label>{t(item.labelKey)}</Label>
                    <p className="text-xs text-muted-foreground">{t(item.descKey)}</p>
                  </div>
                  {toggle ? (
                    <Switch
                      checked={brand.nav[toggle]}
                      onCheckedChange={(checked) => onToggleNav(toggle, checked)}
                    />
                  ) : (
                    <span className="shrink-0 pt-1 text-xs text-muted-foreground">
                      {t('admin.system.nav.alwaysVisible')}
                    </span>
                  )}
                </div>
              )
            })}
          </div>
        ))}
      </div>

      <div className="flex justify-end">
        <Button onClick={onSave} disabled={savingBrand}>
          {savingBrand
            ? t('admin.system.saving')
            : t('admin.system.nav.save')}
        </Button>
      </div>
    </div>
  )
}

type AuthSettingsPanelProps = {
  /** 登录/注册方式配置 */
  authConfig: AuthConfig
  /** SMTP 是否已保存过密码(决定邮箱注册开关可用性) */
  emailHasPassword: boolean
  /** 登录方式是否正在保存 */
  savingAuth: boolean
  onToggleAuthField: (key: AuthToggleField, value: boolean) => void
  onContactRequirementChange: (
    value: NonNullable<AuthConfig['third_party_contact_requirement']>
  ) => void
  onSave: () => void
}

/**
 * 登录与注册方式配置表单
 *
 * Args:
 *   props: 登录/注册配置、保存状态与交互回调
 */
function AuthSettingsPanel({
  authConfig,
  emailHasPassword,
  savingAuth,
  onToggleAuthField,
  onContactRequirementChange,
  onSave,
}: AuthSettingsPanelProps) {
  const { t } = useI18n()
  const passwordEnabled = Boolean(authConfig.phone_login_enabled)
  const emailLoginEnabled = Boolean(authConfig.email_login_enabled)

  return (
    <div className="space-y-4">
      <div className="rounded-lg border p-5">
        <p className="text-sm font-semibold">{t('admin.system.auth.loginMethods')}</p>
        <div className="mt-3 space-y-3">
          <ToggleRow
            id="login-sso"
            label={t('admin.system.auth.sso')}
            hint={t('admin.system.auth.ssoHint')}
            checked={authConfig.sso_enabled}
            disabled={
              savingAuth ||
              (authConfig.sso_enabled &&
                !passwordEnabled &&
                !emailLoginEnabled &&
                !authConfig.third_party_enabled)
            }
            onChange={(checked) => onToggleAuthField('sso_enabled', checked)}
          />
          <ToggleRow
            id="login-phone-password"
            label={t('admin.system.auth.password')}
            hint={t('admin.system.auth.passwordHint')}
            checked={passwordEnabled}
            disabled={
              savingAuth ||
              (passwordEnabled &&
                !authConfig.sso_enabled &&
                !emailLoginEnabled &&
                !authConfig.third_party_enabled)
            }
            onChange={(checked) => onToggleAuthField('phone_login_enabled', checked)}
          />
          <ToggleRow
            id="login-email"
            label={t('admin.system.auth.emailLogin')}
            hint={t('admin.system.auth.emailLoginHint')}
            checked={emailLoginEnabled}
            disabled={savingAuth}
            onChange={(checked) => onToggleAuthField('email_login_enabled', checked)}
          />
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          {t('admin.system.auth.keepOne')}
        </p>
      </div>

      <div className="rounded-lg border p-5">
        <p className="text-sm font-semibold">{t('admin.system.auth.otherMethods')}</p>
        <div className="mt-3 space-y-3">
          <ToggleRow
            id="login-third-party"
            label={t('admin.system.auth.thirdParty')}
            hint={t('admin.system.auth.thirdPartyHint')}
            checked={Boolean(authConfig.third_party_enabled)}
            disabled={savingAuth}
            onChange={(checked) => onToggleAuthField('third_party_enabled', checked)}
          />
        </div>
        {/* 平台配置内嵌在「其他登录方式」卡片, 避免系统管理顶部再维护一个独立视图 */}
        <div className="mt-4 border-t pt-4">
          <ThirdPartyLoginManagement />
        </div>
      </div>

      <div className="rounded-lg border p-5">
        <p className="text-sm font-semibold">{t('admin.system.auth.registration')}</p>
        <div className="mt-3 space-y-3">
          <ToggleRow
            id="registration-enabled"
            label={t('admin.system.auth.registrationEnabled')}
            hint={t('admin.system.auth.registrationHint')}
            checked={Boolean(authConfig.registration_enabled)}
            disabled={savingAuth}
            onChange={(checked) => onToggleAuthField('registration_enabled', checked)}
          />
          <ToggleRow
            id="registration-email"
            label={t('admin.system.auth.emailRegistration')}
            hint={t('admin.system.auth.emailRegistrationHint')}
            checked={Boolean(authConfig.email_registration_enabled)}
            disabled={savingAuth || !emailHasPassword || !authConfig.registration_enabled}
            onChange={(checked) => onToggleAuthField('email_registration_enabled', checked)}
          />
          <ToggleRow
            id="registration-third-party"
            label={t('admin.system.auth.thirdPartyRegistration')}
            hint={t('admin.system.auth.thirdPartyRegistrationHint')}
            checked={Boolean(authConfig.third_party_registration_enabled)}
            disabled={savingAuth || !authConfig.registration_enabled}
            onChange={(checked) => onToggleAuthField('third_party_registration_enabled', checked)}
          />
          <div className="space-y-1 pt-1">
            <Label htmlFor="third-party-contact">{t('admin.system.auth.thirdPartyContact')}</Label>
            <Select
              value={authConfig.third_party_contact_requirement || 'none'}
              onValueChange={(value) =>
                onContactRequirementChange(
                  value as NonNullable<AuthConfig['third_party_contact_requirement']>,
                )
              }
              className="w-full max-w-xs"
            >
              <SelectTrigger
                id="third-party-contact"
                disabled={savingAuth}
                className="h-9"
              >
                <SelectValue
                  placeholder={t(
                    CONTACT_REQUIREMENT_OPTIONS.find(
                      (option) =>
                        option.value === (authConfig.third_party_contact_requirement || 'none'),
                    )?.labelKey ?? 'admin.system.auth.contactNone',
                  )}
                />
              </SelectTrigger>
              <SelectContent>
                {CONTACT_REQUIREMENT_OPTIONS.map((option) => (
                  <SelectItem
                    key={option.value}
                    value={option.value}
                    disabled={option.disabled}
                  >
                    {t(option.labelKey)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-xs text-muted-foreground">{t('admin.system.auth.contactSmsHint')}</p>
          </div>
        </div>
      </div>

      <div className="flex justify-end">
        <Button onClick={onSave} disabled={savingAuth}>
          {savingAuth
            ? t('admin.system.saving')
            : t('admin.system.auth.save')}
        </Button>
      </div>
    </div>
  )
}

type EmailSettingsPanelProps = {
  /** SMTP 配置 */
  emailConfig: EmailConfig
  /** 新输入的 SMTP 密码(只写不读) */
  emailPassword: string
  /** 邮箱配置是否正在保存 */
  savingAuth: boolean
  /** SMTP 端口是否合法 */
  emailPortValid: boolean
  /** SMTP 必填项与端口是否齐全 */
  emailFormReady: boolean
  onUpdateEmailConfig: (patch: Partial<EmailConfig>) => void
  onEmailPasswordChange: (value: string) => void
  onSave: () => void
  onTest: () => void
}

/**
 * SMTP 邮箱投递配置表单
 *
 * Args:
 *   props: SMTP 配置、校验状态与交互回调
 */
function EmailSettingsPanel({
  emailConfig,
  emailPassword,
  savingAuth,
  emailPortValid,
  emailFormReady,
  onUpdateEmailConfig,
  onEmailPasswordChange,
  onSave,
  onTest,
}: EmailSettingsPanelProps) {
  const { t } = useI18n()

  return (
    <div className="space-y-4 rounded-lg border p-6">
      <div className="grid gap-4 md:grid-cols-2">
        <ConfigTextField label={t('admin.system.email.host')} value={emailConfig.host} onChange={(value) => onUpdateEmailConfig({ host: value })} />
        <ConfigTextField label={t('admin.system.email.port')} type="number" value={String(emailConfig.port)} onChange={(value) => onUpdateEmailConfig({ port: Number(value) || 0 })} />
        <ConfigTextField label={t('admin.system.email.username')} value={emailConfig.username} onChange={(value) => onUpdateEmailConfig({ username: value })} />
        <ConfigTextField label={t('admin.system.email.sender')} value={emailConfig.sender} onChange={(value) => onUpdateEmailConfig({ sender: value })} />
        <div className="space-y-1">
          <Label htmlFor="smtp-password">{t('admin.system.email.password')}</Label>
          <Input id="smtp-password" type="password" autoComplete="new-password" value={emailPassword} onChange={(event) => onEmailPasswordChange(event.target.value)} placeholder={emailConfig.has_password ? t('admin.system.email.passwordSaved') : ''} />
        </div>
      </div>
      <ToggleRow id="smtp-ssl" label={t('admin.system.email.useSsl')} hint="" checked={emailConfig.use_ssl} disabled={savingAuth} onChange={(checked) => onUpdateEmailConfig({ use_ssl: checked })} />
      <ToggleRow id="smtp-starttls" label={t('admin.system.email.useStarttls')} hint="" checked={emailConfig.use_starttls} disabled={savingAuth} onChange={(checked) => onUpdateEmailConfig({ use_starttls: checked })} />
      {!emailPortValid && (
        <p className="text-xs text-destructive">{t('admin.system.email.portInvalid')}</p>
      )}
      <p className="text-xs text-muted-foreground">{t('admin.system.email.secretWriteOnly')}</p>
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onTest} disabled={!emailConfig.has_password}>{t('admin.system.email.test')}</Button>
        <Button onClick={onSave} disabled={savingAuth || !emailFormReady}>
          {savingAuth ? t('admin.system.saving') : t('admin.system.email.save')}
        </Button>
      </div>
    </div>
  )
}

type AgentSettingsPanelProps = {
  /** Agent 通用参数配置 */
  config: AgentConfig
  /** 是否具备 Agent 配置写权限 */
  canWriteSettings: boolean
  /** Agent 配置是否正在保存 */
  saving: boolean
  onUpdateField: (key: keyof AgentConfig, value: string | number) => void
  onSave: () => void
}

/**
 * Agent 通用参数配置表单
 *
 * Args:
 *   props: Agent 配置、写权限与交互回调
 */
function AgentSettingsPanel({
  config,
  canWriteSettings,
  saving,
  onUpdateField,
  onSave,
}: AgentSettingsPanelProps) {
  const { t } = useI18n()

  return (
    <>
      <div className="space-y-4 rounded-lg border p-6">
        {!canWriteSettings && (
          <p className="text-xs text-muted-foreground">
            {t('admin.system.agent.readonlyHint')}
          </p>
        )}
        <div className="space-y-1.5">
          <Label>{t('admin.system.agent.maxIterations')}</Label>
          <Input
            type="number"
            value={config.max_iterations ?? ''}
            disabled={!canWriteSettings}
            onChange={(e) => onUpdateField('max_iterations', Number(e.target.value))}
            placeholder={t('admin.system.agent.maxIterationsPlaceholder')}
          />
          <p className="text-xs text-muted-foreground">
            {t('admin.system.agent.maxIterationsHint')}
          </p>
        </div>

        <div className="space-y-1.5">
          <Label>{t('admin.system.agent.maxRetries')}</Label>
          <Input
            type="number"
            value={config.max_retries ?? ''}
            disabled={!canWriteSettings}
            onChange={(e) => onUpdateField('max_retries', Number(e.target.value))}
            placeholder={t('admin.system.agent.maxRetriesPlaceholder')}
          />
          <p className="text-xs text-muted-foreground">
            {t('admin.system.agent.maxRetriesHint')}
          </p>
        </div>

        <div className="space-y-1.5">
          <Label>{t('admin.system.agent.maxSearchResults')}</Label>
          <Input
            type="number"
            value={config.max_search_results ?? ''}
            disabled={!canWriteSettings}
            onChange={(e) => onUpdateField('max_search_results', Number(e.target.value))}
            placeholder={t('admin.system.agent.maxSearchResultsPlaceholder')}
          />
          <p className="text-xs text-muted-foreground">
            {t('admin.system.agent.maxSearchResultsHint')}
          </p>
        </div>

        <div className="space-y-2 border-t pt-4">
          <Label>{t('admin.system.agent.skillExtraction')}</Label>
          <SegmentedControl
            options={SKILL_EXTRACTION_OPTIONS.map((option) => ({
              value: option.value,
              label: t(option.labelKey),
            }))}
            value={(config.skill_extraction_mode as SkillExtractionMode) || 'auto'}
            disabled={!canWriteSettings}
            onChange={(value) => onUpdateField('skill_extraction_mode', value)}
            ariaLabel={t('admin.system.agent.skillExtractionAria')}
          />
          <p className="text-xs text-muted-foreground">
            {t(
              SKILL_EXTRACTION_HINTS[
                (config.skill_extraction_mode as SkillExtractionMode) || 'auto'
              ],
            )}
          </p>
        </div>
      </div>

      {canWriteSettings && (
        <div className="flex justify-end">
          <Button onClick={onSave} disabled={saving}>
            {saving ? t('admin.system.saving') : t('admin.system.agent.save')}
          </Button>
        </div>
      )}
    </>
  )
}

type GeneralConfigTabPanelsProps = {
  /** 当前可用标签页 */
  currentTab: GeneralConfigTabKey
  /** 是否超级管理员(品牌/导航/登录/邮件仅超管可见) */
  isSuperAdmin: boolean
  /** 平台品牌与侧边栏当前配置(尚未加载时为 null) */
  brand: UiSettings | null
  /** Agent 通用参数配置 */
  config: AgentConfig
  /** 登录/注册方式配置 */
  authConfig: AuthConfig
  /** SMTP 配置 */
  emailConfig: EmailConfig
  /** 新输入的 SMTP 密码(只写不读) */
  emailPassword: string
  /** SMTP 端口是否合法 */
  emailPortValid: boolean
  /** SMTP 必填项与端口是否齐全 */
  emailFormReady: boolean
  /** 是否具备 Agent 配置写权限 */
  canWriteSettings: boolean
  /** Agent 配置是否正在保存 */
  saving: boolean
  /** 登录/邮箱配置是否正在保存 */
  savingAuth: boolean
  /** 品牌配置是否正在保存 */
  savingBrand: boolean
  /** 列表动效开关 */
  motionEnabled: boolean
  /** 图片选择器当前文件名(本地化展示) */
  imageFileNames: Partial<Record<BrandImageKey, string>>
  onUpdateBrandField: (key: 'app_name' | 'app_nickname' | 'app_creator', value: string) => void
  onUpdateHeaderMode: (value: AppHeaderMode) => void
  onToggleNav: (key: NavToggle, value: boolean) => void
  onAddBrandLine: () => void
  onUpdateBrandLine: (index: number, patch: Partial<LoginBrandLine>) => void
  onRemoveBrandLine: (index: number) => void
  onPickImage: (key: BrandImageKey) => void
  onRegisterImageInput: (key: BrandImageKey, element: HTMLInputElement | null) => void
  onImageChange: (
    key: BrandImageKey,
    label: string
  ) => (event: ChangeEvent<HTMLInputElement>) => void
  onClearBrandImage: (key: BrandImageKey) => void
  onSaveBrand: () => void
  onToggleAuthField: (key: AuthToggleField, value: boolean) => void
  onContactRequirementChange: (
    value: NonNullable<AuthConfig['third_party_contact_requirement']>
  ) => void
  onSaveAuth: () => void
  onUpdateEmailConfig: (patch: Partial<EmailConfig>) => void
  onEmailPasswordChange: (value: string) => void
  onSaveEmail: () => void
  onTestEmail: () => void
  onUpdateAgentField: (key: keyof AgentConfig, value: string | number) => void
  onSaveAgent: () => void
}

/**
 * 通用配置当前标签页内容
 *
 * 按标签页与权限选择渲染对应表单面板; 品牌/导航/登录/邮件仅超管可见,
 * Agent 配置按 `admin.settings.read` 可见、写入口按 `admin.settings.write` 控制。
 *
 * Args:
 *   props: 当前标签页、各配置状态与交互回调
 */
export function GeneralConfigTabPanels({
  currentTab,
  isSuperAdmin,
  brand,
  config,
  authConfig,
  emailConfig,
  emailPassword,
  emailPortValid,
  emailFormReady,
  canWriteSettings,
  saving,
  savingAuth,
  savingBrand,
  motionEnabled,
  imageFileNames,
  onUpdateBrandField,
  onUpdateHeaderMode,
  onToggleNav,
  onAddBrandLine,
  onUpdateBrandLine,
  onRemoveBrandLine,
  onPickImage,
  onRegisterImageInput,
  onImageChange,
  onClearBrandImage,
  onSaveBrand,
  onToggleAuthField,
  onContactRequirementChange,
  onSaveAuth,
  onUpdateEmailConfig,
  onEmailPasswordChange,
  onSaveEmail,
  onTestEmail,
  onUpdateAgentField,
  onSaveAgent,
}: GeneralConfigTabPanelsProps) {
  return (
    <>
      {currentTab === 'brand' && isSuperAdmin && brand && (
        <BrandSettingsPanel
          brand={brand}
          savingBrand={savingBrand}
          motionEnabled={motionEnabled}
          imageFileNames={imageFileNames}
          onUpdateBrandField={onUpdateBrandField}
          onUpdateHeaderMode={onUpdateHeaderMode}
          onAddBrandLine={onAddBrandLine}
          onUpdateBrandLine={onUpdateBrandLine}
          onRemoveBrandLine={onRemoveBrandLine}
          onPickImage={onPickImage}
          onRegisterImageInput={onRegisterImageInput}
          onImageChange={onImageChange}
          onClearBrandImage={onClearBrandImage}
          onSave={onSaveBrand}
        />
      )}

      {currentTab === 'nav' && isSuperAdmin && brand && (
        <NavSettingsPanel
          brand={brand}
          savingBrand={savingBrand}
          motionEnabled={motionEnabled}
          onToggleNav={onToggleNav}
          onSave={onSaveBrand}
        />
      )}

      {currentTab === 'auth' && isSuperAdmin && (
        <AuthSettingsPanel
          authConfig={authConfig}
          emailHasPassword={emailConfig.has_password}
          savingAuth={savingAuth}
          onToggleAuthField={onToggleAuthField}
          onContactRequirementChange={onContactRequirementChange}
          onSave={onSaveAuth}
        />
      )}

      {currentTab === 'email' && isSuperAdmin && (
        <EmailSettingsPanel
          emailConfig={emailConfig}
          emailPassword={emailPassword}
          savingAuth={savingAuth}
          emailPortValid={emailPortValid}
          emailFormReady={emailFormReady}
          onUpdateEmailConfig={onUpdateEmailConfig}
          onEmailPasswordChange={onEmailPasswordChange}
          onSave={onSaveEmail}
          onTest={onTestEmail}
        />
      )}

      {currentTab === 'agent' && (
        <AgentSettingsPanel
          config={config}
          canWriteSettings={canWriteSettings}
          saving={saving}
          onUpdateField={onUpdateAgentField}
          onSave={onSaveAgent}
        />
      )}
    </>
  )
}

/**
 * 单行开关配置项
 *
 * 文案不绑定开关: 仅点击开关本身切换, 避免误触描述文字。
 *
 * Args:
 *   props: 开关标识、标题、说明、选中态与变更回调
 */
function ToggleRow({
  id,
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  id: string
  label: string
  hint: string
  checked: boolean
  disabled?: boolean
  onChange: (checked: boolean) => void
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="space-y-1">
        {/* 文案不绑定开关: 仅点击开关本身切换, 避免误触描述文字 */}
        <span className="text-sm font-medium">{label}</span>
        {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
      </div>
      <Switch id={id} aria-label={label} checked={checked} disabled={disabled} onCheckedChange={onChange} />
    </div>
  )
}

/**
 * 带标签的配置文本输入项
 *
 * Args:
 *   props: 标签、当前值、类型与变更回调
 */
function ConfigTextField({
  label,
  value,
  onChange,
  type = 'text',
}: {
  label: string
  value: string
  onChange: (value: string) => void
  type?: 'text' | 'number' | 'email' | 'password'
}) {
  const id = `email-config-${label.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} type={type} value={value} onChange={(event) => onChange(event.target.value)} />
    </div>
  )
}
