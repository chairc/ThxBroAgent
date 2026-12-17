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

import { useState, useEffect, useRef, type CSSProperties } from 'react'
import type { ChangeEvent } from 'react'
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
import { Bot, Palette, PanelLeft, ShieldCheck, Mail } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { toast } from 'sonner'
import { configApi, systemSettingsApi } from '@/lib/api'
import { useI18n } from '@/i18n/provider'
import type { MessageKey } from '@/i18n/types'
import { useAuth } from '@/providers/auth-provider'
import { useAppSettings } from '@/providers/app-settings-provider'
import { useMotion } from '@/providers/motion-provider'
import { deferTask } from '@/lib/ui/defer'
import { cn } from '@/lib/utils'
import type { AgentConfig, AuthConfig, EmailConfig } from '@/lib/api/types'
import type {
  AppHeaderMode,
  LoginBrandLine,
  LoginBrandLineStyle,
  NavVisibility,
  UiSettings,
} from '@/lib/api'
import { AdminSectionLayout } from './admin-section-layout'
import { ThirdPartyLoginManagement } from './third-party-login'

/** LOGO/Banner 体积上限(与后端校验保持一致): 512KB */
const MAX_LOGO_BYTES = 512 * 1024

/** 侧边栏标题样式选项 */
const HEADER_MODE_OPTIONS: { value: AppHeaderMode; labelKey: MessageKey }[] = [
  { value: 'icon', labelKey: 'admin.system.brand.headerModeIcon' },
  { value: 'banner', labelKey: 'admin.system.brand.headerModeBanner' },
]

/** 可上传的图片字段(LOGO/Banner 的浅色与深色版本) */
type BrandImageKey = 'app_logo' | 'app_logo_dark' | 'app_banner' | 'app_banner_dark'

/** 登录页标语行样式选项与展示名 */
const LOGIN_LINE_STYLE_OPTIONS: { value: LoginBrandLineStyle; labelKey: MessageKey }[] = [
  { value: 'default', labelKey: 'admin.system.brand.lineStyleDefault' },
  { value: 'subtle', labelKey: 'admin.system.brand.lineStyleSubtle' },
  { value: 'accent', labelKey: 'admin.system.brand.lineStyleAccent' },
]

/** 登录页标语最大行数(与后端校验一致) */
const LOGIN_BRAND_LINES_MAX = 6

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

/**
 * 侧边栏显隐开关
 *
 * 分组与左侧面板(工作区 / 协作 / 更多)保持一致, 仅顶层入口可开关;
 * 无 toggle 的条目为常驻入口。
 */
type NavToggle = keyof Omit<NavVisibility, 'more_items'>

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

/** 通用配置左侧标签页 */
type ConfigTabKey = 'brand' | 'nav' | 'auth' | 'email' | 'agent'

const CONFIG_TABS: {
  key: ConfigTabKey
  labelKey: MessageKey
  hintKey: MessageKey
  icon: LucideIcon
}[] = [
  {
    key: 'brand',
    labelKey: 'admin.system.tabs.brandLabel',
    hintKey: 'admin.system.tabs.brandHint',
    icon: Palette,
  },
  {
    key: 'nav',
    labelKey: 'admin.system.tabs.navLabel',
    hintKey: 'admin.system.tabs.navHint',
    icon: PanelLeft,
  },
  {
    key: 'auth',
    labelKey: 'admin.system.tabs.authLabel',
    hintKey: 'admin.system.tabs.authHint',
    icon: ShieldCheck,
  },
  { key: 'email', labelKey: 'admin.system.tabs.emailLabel', hintKey: 'admin.system.tabs.emailHint', icon: Mail },
  {
    key: 'agent',
    labelKey: 'admin.system.tabs.agentLabel',
    hintKey: 'admin.system.tabs.agentHint',
    icon: Bot,
  },
]

/**
 * 通用配置视图
 *
 * Agent通用参数配置: max_iterations/max_retries/max_search_results/技能提炼模式
 * 登录配置与 SMTP 邮箱投递配置(仅超级管理员可改)
 * 复用现有 configApi.getAgentConfig() / configApi.updateAgentConfig() / configApi.*AuthConfig()
 */
export function GeneralConfig() {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const { user, can } = useAuth()
  const { refresh: refreshAppSettings } = useAppSettings()
  // 品牌/导航/登录/邮件仍为超管专属接口；Agent 通用配置按 admin.settings.read/write 判定
  const isSuperAdmin = user?.role === 'super_admin'
  const canReadSettings = can('admin.settings.read')
  const canWriteSettings = can('admin.settings.write')
  const [config, setConfig] = useState<AgentConfig>({})
  const [authConfig, setAuthConfig] = useState<AuthConfig>({
    sso_enabled: true,
    phone_login_enabled: true,
    email_login_enabled: true,
    third_party_enabled: false,
    registration_enabled: false,
    email_registration_enabled: false,
    third_party_registration_enabled: false,
    third_party_contact_requirement: 'none',
  })
  const [emailConfig, setEmailConfig] = useState<EmailConfig>({
    host: '', port: 587, username: '', sender: '', use_ssl: false, use_starttls: true, has_password: false,
  })
  const [emailPassword, setEmailPassword] = useState('')
  // 平台品牌/侧边栏显隐(仅超级管理员可读写, DB > config.yaml > 代码默认值)
  const [brand, setBrand] = useState<UiSettings | null>(null)
  /** 图片选择器当前文件名: 用本地化文本替代浏览器原生控件文案 */
  const [imageFileNames, setImageFileNames] = useState<Partial<Record<BrandImageKey, string>>>({})
  /** 图片文件输入框引用(隐藏原生控件, 由「选择图片」按钮触发) */
  const imageInputRefs = useRef<Partial<Record<BrandImageKey, HTMLInputElement | null>>>({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [savingAuth, setSavingAuth] = useState(false)
  const [savingBrand, setSavingBrand] = useState(false)
  // 左侧标签页: 默认平台品牌, 权限延迟就绪时回退到当前可用标签
  const [activeTab, setActiveTab] = useState<ConfigTabKey>('brand')
  const visibleTabs = CONFIG_TABS.filter((tab) => (
    tab.key === 'agent' ? canReadSettings : isSuperAdmin
  ))
  const currentTab = visibleTabs.some((tab) => tab.key === activeTab)
    ? activeTab
    : (visibleTabs[0]?.key ?? 'agent')

  useEffect(() => {
    // 初始化加载配置：推迟到微任务，避免 effect 内同步 setState
    deferTask(async () => {
      try {
        setLoading(true)
        // Agent 配置按 admin.settings.read 加载；无查看码时不请求
        if (canReadSettings) {
          const data = await configApi.getAgentConfig()
          setConfig(data || {})
        }
        // 登录方式/平台品牌/侧边栏显隐仅超级管理员可修改,其他管理员不请求
        if (isSuperAdmin) {
          const authData = await configApi.getAuthConfig()
          if (authData) setAuthConfig(authData)
          const emailData = await configApi.getEmailConfig()
          if (emailData) setEmailConfig(emailData)
          const settings = await systemSettingsApi.getAdmin()
          if (settings?.effective) setBrand(settings.effective)
        }
      } catch {
        toast.error(t('admin.system.loadFailed'))
      } finally {
        setLoading(false)
      }
    })
  }, [canReadSettings, isSuperAdmin, t])

  const handleSave = async () => {
    setSaving(true)
    try {
      await configApi.updateAgentConfig(config)
      toast.success(t('admin.system.agent.saved'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.system.agent.saveFailed'))
    } finally {
      setSaving(false)
    }
  }

  const handleSaveAuth = async () => {
    setSavingAuth(true)
    try {
      const updated = await configApi.updateAuthConfig(authConfig)
      if (updated) setAuthConfig(updated)
      toast.success(t('admin.system.auth.saved'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.system.auth.saveFailed'))
    } finally {
      setSavingAuth(false)
    }
  }

  const updateField = (key: keyof AgentConfig, value: string | number) => {
    setConfig((prev) => ({ ...prev, [key]: value }))
  }

  const updateAuthField = (
    key: 'sso_enabled' | 'phone_login_enabled' | 'email_login_enabled' | 'third_party_enabled' |
      'registration_enabled' | 'email_registration_enabled' | 'third_party_registration_enabled',
    value: boolean
  ) => {
    setAuthConfig((prev) => ({ ...prev, [key]: value }))
  }

  const passwordEnabled = Boolean(authConfig.phone_login_enabled)
  const emailLoginEnabled = Boolean(authConfig.email_login_enabled)

  /** SMTP 表单校验: 端口必须在 1-65535, 必填项不能为空白 */
  const emailPortValid =
    Number.isInteger(emailConfig.port) && emailConfig.port >= 1 && emailConfig.port <= 65535
  const emailFormReady =
    emailPortValid &&
    Boolean(emailConfig.host.trim() && emailConfig.username.trim() && emailConfig.sender.trim())

  const handleSaveEmail = async () => {
    if (!emailFormReady) return
    setSavingAuth(true)
    try {
      const updated = await configApi.updateEmailConfig({
        host: emailConfig.host.trim(),
        port: emailConfig.port,
        username: emailConfig.username.trim(),
        password: emailPassword,
        sender: emailConfig.sender.trim(),
        use_ssl: emailConfig.use_ssl,
        use_starttls: emailConfig.use_starttls,
      })
      setEmailConfig(updated)
      setEmailPassword('')
      toast.success(t('admin.system.email.saved'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.system.email.saveFailed'))
    } finally {
      setSavingAuth(false)
    }
  }

  const handleTestEmail = async () => {
    try {
      await configApi.sendTestEmail()
      toast.success(t('admin.system.email.testSent'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.system.email.testFailed'))
    }
  }

  const updateBrandField = (key: 'app_name' | 'app_nickname' | 'app_creator', value: string) => {
    setBrand((prev) => (prev ? { ...prev, [key]: value } : prev))
  }

  const updateNavField = (key: keyof Omit<NavVisibility, 'more_items'>, value: boolean) => {
    setBrand((prev) => (prev ? { ...prev, nav: { ...prev.nav, [key]: value } } : prev))
  }

  /** 登录页标语行: 新增/修改/删除(最多 LOGIN_BRAND_LINES_MAX 行) */
  const addBrandLine = () => {
    setBrand((prev) =>
      prev && prev.login_brand_lines.length < LOGIN_BRAND_LINES_MAX
        ? {
            ...prev,
            login_brand_lines: [...prev.login_brand_lines, { text: '', style: 'subtle' }],
          }
        : prev
    )
  }

  const updateBrandLine = (index: number, patch: Partial<LoginBrandLine>) => {
    setBrand((prev) =>
      prev
        ? {
            ...prev,
            login_brand_lines: prev.login_brand_lines.map((line, i) =>
              i === index ? { ...line, ...patch } : line
            ),
          }
        : prev
    )
  }

  const removeBrandLine = (index: number) => {
    setBrand((prev) =>
      prev
        ? {
            ...prev,
            login_brand_lines: prev.login_brand_lines.filter((_, i) => i !== index),
          }
        : prev
    )
  }

  /**
   * 本地选择 LOGO / Banner: 转 data URL 存库
   * (登录页/侧边栏可免鉴权直接展示, 避免OSS鉴权链路)
   */
  const handleImageChange = (key: BrandImageKey, label: string) => (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!file.type.startsWith('image/')) {
      toast.error(t('admin.system.brand.invalidImage'))
      return
    }
    if (file.size > MAX_LOGO_BYTES) {
      toast.error(t('admin.system.brand.imageTooLarge', { label }))
      return
    }
    setImageFileNames((prev) => ({ ...prev, [key]: file.name }))
    const reader = new FileReader()
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : ''
      setBrand((prev) => (prev ? { ...prev, [key]: result } : prev))
    }
    reader.onerror = () => toast.error(t('admin.system.brand.imageReadFailed', { label }))
    reader.readAsDataURL(file)
  }

  /** 图片配置行(LOGO/Banner 的浅色与深色版本共用): 预览 + 上传 + 清除 */
  const renderImagePicker = (key: BrandImageKey, label: string, hint: string, variant: 'logo' | 'banner') => {
    const value = brand?.[key] ?? ''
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
              onClick={() => imageInputRefs.current[key]?.click()}
            >
              {t('admin.system.brand.chooseImage')}
            </Button>
            <span className="max-w-[160px] truncate text-xs text-muted-foreground">
              {imageFileNames[key] ?? t('admin.system.brand.noFileChosen')}
            </span>
            <input
              ref={(element) => {
                imageInputRefs.current[key] = element
              }}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={handleImageChange(key, label)}
            />
            {value && (
              <Button
                variant="ghost"
                className="cursor-pointer"
                onClick={() => {
                  setBrand((prev) => (prev ? { ...prev, [key]: '' } : prev))
                  setImageFileNames((prev) => ({ ...prev, [key]: undefined }))
                }}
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

  const handleSaveBrand = async () => {
    if (!brand) return
    setSavingBrand(true)
    try {
      const updated = await systemSettingsApi.update({
        app_name: brand.app_name,
        app_nickname: brand.app_nickname,
        app_creator: brand.app_creator,
        app_logo: brand.app_logo,
        app_logo_dark: brand.app_logo_dark,
        app_header_mode: brand.app_header_mode,
        app_banner: brand.app_banner,
        app_banner_dark: brand.app_banner_dark,
        // 空行不提交; 全部清空时提交空数组, 后端删除覆盖项并回退默认文案
        login_brand_lines: brand.login_brand_lines
          .map((line) => ({ text: line.text.trim(), style: line.style }))
          .filter((line) => line.text),
        ui_nav: brand.nav,
      })
      if (updated?.effective) setBrand(updated.effective)
      await refreshAppSettings()
      toast.success(t('admin.system.brand.saved'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('admin.system.brand.saveFailed'))
    } finally {
      setSavingBrand(false)
    }
  }

  if (loading) {
    return <div className="text-center py-16 text-muted-foreground">{t('common.loading')}</div>
  }

  if (visibleTabs.length === 0) {
    return <div className="text-center py-16 text-muted-foreground">{t('admin.system.noPermission')}</div>
  }

  return (
    <AdminSectionLayout
      ariaLabel={t('admin.system.tabs.ariaLabel')}
      tabs={visibleTabs.map((tab) => ({
        value: tab.key,
        label: t(tab.labelKey),
        hint: t(tab.hintKey),
        icon: tab.icon,
      }))}
      value={currentTab}
      onChange={setActiveTab}
    >
      {/* 分类内容区内滚动: 与左侧标签、右侧标题的位置保持固定 */}
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto">
      {currentTab === 'brand' && isSuperAdmin && brand && (
        <div className="space-y-4">
          <div className="space-y-4 rounded-lg border p-6">
            <div className="space-y-1.5">
              <Label htmlFor="platform-name">{t('admin.system.brand.name')}</Label>
              <Input
                id="platform-name"
                value={brand.app_name}
                maxLength={64}
                onChange={(e) => updateBrandField('app_name', e.target.value)}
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
                onChange={(e) => updateBrandField('app_nickname', e.target.value)}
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
                onChange={(e) => updateBrandField('app_creator', e.target.value)}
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
                      onChange={(e) => updateBrandLine(index, { text: e.target.value })}
                      className="flex-1"
                    />
                    <Select
                      value={line.style}
                      onValueChange={(value) =>
                        updateBrandLine(index, { style: value as LoginBrandLineStyle })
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
                      onClick={() => removeBrandLine(index)}
                      disabled={brand.login_brand_lines.length <= 1}
                    >
                      {t('common.delete')}
                    </Button>
                  </div>
                ))}
              </div>

              <Button
                variant="outline"
                onClick={addBrandLine}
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
                onChange={(value) => setBrand((prev) => (prev ? { ...prev, app_header_mode: value } : prev))}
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
            <Button onClick={handleSaveBrand} disabled={savingBrand}>
              {savingBrand
                ? t('admin.system.saving')
                : t('admin.system.brand.save')}
            </Button>
          </div>
        </div>
      )}

      {currentTab === 'nav' && isSuperAdmin && brand && (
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
                          onCheckedChange={(checked) => updateNavField(toggle, checked)}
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
            <Button onClick={handleSaveBrand} disabled={savingBrand}>
              {savingBrand
                ? t('admin.system.saving')
                : t('admin.system.nav.save')}
            </Button>
          </div>
        </div>
      )}

      {currentTab === 'auth' && isSuperAdmin && (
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
                onChange={(checked) => updateAuthField('sso_enabled', checked)}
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
                onChange={(checked) => updateAuthField('phone_login_enabled', checked)}
              />
              <ToggleRow
                id="login-email"
                label={t('admin.system.auth.emailLogin')}
                hint={t('admin.system.auth.emailLoginHint')}
                checked={emailLoginEnabled}
                disabled={savingAuth}
                onChange={(checked) => updateAuthField('email_login_enabled', checked)}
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
                onChange={(checked) => updateAuthField('third_party_enabled', checked)}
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
                onChange={(checked) => updateAuthField('registration_enabled', checked)}
              />
              <ToggleRow
                id="registration-email"
                label={t('admin.system.auth.emailRegistration')}
                hint={t('admin.system.auth.emailRegistrationHint')}
                checked={Boolean(authConfig.email_registration_enabled)}
                disabled={savingAuth || !emailConfig.has_password || !authConfig.registration_enabled}
                onChange={(checked) => updateAuthField('email_registration_enabled', checked)}
              />
              <ToggleRow
                id="registration-third-party"
                label={t('admin.system.auth.thirdPartyRegistration')}
                hint={t('admin.system.auth.thirdPartyRegistrationHint')}
                checked={Boolean(authConfig.third_party_registration_enabled)}
                disabled={savingAuth || !authConfig.registration_enabled}
                onChange={(checked) => updateAuthField('third_party_registration_enabled', checked)}
              />
              <div className="space-y-1 pt-1">
                <Label htmlFor="third-party-contact">{t('admin.system.auth.thirdPartyContact')}</Label>
                <Select
                  value={authConfig.third_party_contact_requirement || 'none'}
                  onValueChange={(value) =>
                    setAuthConfig((prev) => ({
                      ...prev,
                      third_party_contact_requirement: value as
                        AuthConfig['third_party_contact_requirement'],
                    }))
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
            <Button onClick={handleSaveAuth} disabled={savingAuth}>
              {savingAuth
                ? t('admin.system.saving')
                : t('admin.system.auth.save')}
            </Button>
          </div>
        </div>
      )}

      {currentTab === 'email' && isSuperAdmin && (
        <div className="space-y-4 rounded-lg border p-6">
          <div className="grid gap-4 md:grid-cols-2">
            <ConfigTextField label={t('admin.system.email.host')} value={emailConfig.host} onChange={(value) => setEmailConfig((prev) => ({ ...prev, host: value }))} />
            <ConfigTextField label={t('admin.system.email.port')} type="number" value={String(emailConfig.port)} onChange={(value) => setEmailConfig((prev) => ({ ...prev, port: Number(value) || 0 }))} />
            <ConfigTextField label={t('admin.system.email.username')} value={emailConfig.username} onChange={(value) => setEmailConfig((prev) => ({ ...prev, username: value }))} />
            <ConfigTextField label={t('admin.system.email.sender')} value={emailConfig.sender} onChange={(value) => setEmailConfig((prev) => ({ ...prev, sender: value }))} />
            <div className="space-y-1">
              <Label htmlFor="smtp-password">{t('admin.system.email.password')}</Label>
              <Input id="smtp-password" type="password" autoComplete="new-password" value={emailPassword} onChange={(event) => setEmailPassword(event.target.value)} placeholder={emailConfig.has_password ? t('admin.system.email.passwordSaved') : ''} />
            </div>
          </div>
          <ToggleRow id="smtp-ssl" label={t('admin.system.email.useSsl')} hint="" checked={emailConfig.use_ssl} disabled={savingAuth} onChange={(checked) => setEmailConfig((prev) => ({ ...prev, use_ssl: checked }))} />
          <ToggleRow id="smtp-starttls" label={t('admin.system.email.useStarttls')} hint="" checked={emailConfig.use_starttls} disabled={savingAuth} onChange={(checked) => setEmailConfig((prev) => ({ ...prev, use_starttls: checked }))} />
          {!emailPortValid && (
            <p className="text-xs text-destructive">{t('admin.system.email.portInvalid')}</p>
          )}
          <p className="text-xs text-muted-foreground">{t('admin.system.email.secretWriteOnly')}</p>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={handleTestEmail} disabled={!emailConfig.has_password}>{t('admin.system.email.test')}</Button>
            <Button onClick={handleSaveEmail} disabled={savingAuth || !emailFormReady}>
              {savingAuth ? t('admin.system.saving') : t('admin.system.email.save')}
            </Button>
          </div>
        </div>
      )}

      {currentTab === 'agent' && (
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
            onChange={(e) => updateField('max_iterations', Number(e.target.value))}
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
            onChange={(e) => updateField('max_retries', Number(e.target.value))}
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
            onChange={(e) => updateField('max_search_results', Number(e.target.value))}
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
            onChange={(value) => updateField('skill_extraction_mode', value)}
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
      )}

      {canWriteSettings && currentTab === 'agent' && (
        <div className="flex justify-end">
          <Button onClick={handleSave} disabled={saving}>
            {saving ? t('admin.system.saving') : t('admin.system.agent.save')}
          </Button>
        </div>
      )}
      </div>
    </AdminSectionLayout>
  )
}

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
