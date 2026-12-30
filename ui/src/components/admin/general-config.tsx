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

import { useState, useEffect, useRef, type ChangeEvent } from 'react'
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
import type { AgentConfig, AuthConfig, EmailConfig } from '@/lib/api/types'
import type {
  AppHeaderMode,
  LoginBrandLine,
  UiSettings,
} from '@/lib/api'
import { AdminSectionLayout } from './admin-section-layout'
import {
  GeneralConfigTabPanels,
  LOGIN_BRAND_LINES_MAX,
  type AuthToggleField,
  type BrandImageKey,
  type GeneralConfigTabKey,
  type NavToggle,
} from './general-config-tab-panels'

/** LOGO/Banner 体积上限(与后端校验保持一致): 512KB */
const MAX_LOGO_BYTES = 512 * 1024

/** 通用配置左侧标签页 */
const CONFIG_TABS: {
  key: GeneralConfigTabKey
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
  const [activeTab, setActiveTab] = useState<GeneralConfigTabKey>('brand')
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

  const updateAuthField = (key: AuthToggleField, value: boolean) => {
    setAuthConfig((prev) => ({ ...prev, [key]: value }))
  }

  const updateContactRequirement = (
    value: NonNullable<AuthConfig['third_party_contact_requirement']>
  ) => {
    setAuthConfig((prev) => ({ ...prev, third_party_contact_requirement: value }))
  }

  /** SMTP 表单校验: 端口必须在 1-65535, 必填项不能为空白 */
  const emailPortValid =
    Number.isInteger(emailConfig.port) && emailConfig.port >= 1 && emailConfig.port <= 65535
  const emailFormReady =
    emailPortValid &&
    Boolean(emailConfig.host.trim() && emailConfig.username.trim() && emailConfig.sender.trim())

  const updateEmailConfig = (patch: Partial<EmailConfig>) => {
    setEmailConfig((prev) => ({ ...prev, ...patch }))
  }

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

  const updateHeaderMode = (value: AppHeaderMode) => {
    setBrand((prev) => (prev ? { ...prev, app_header_mode: value } : prev))
  }

  const updateNavField = (key: NavToggle, value: boolean) => {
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

  const clearBrandImage = (key: BrandImageKey) => {
    setBrand((prev) => (prev ? { ...prev, [key]: '' } : prev))
    setImageFileNames((prev) => ({ ...prev, [key]: undefined }))
  }

  const pickBrandImage = (key: BrandImageKey) => {
    imageInputRefs.current[key]?.click()
  }

  const registerBrandImageInput = (key: BrandImageKey, element: HTMLInputElement | null) => {
    imageInputRefs.current[key] = element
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
        <GeneralConfigTabPanels
          currentTab={currentTab}
          isSuperAdmin={isSuperAdmin}
          brand={brand}
          config={config}
          authConfig={authConfig}
          emailConfig={emailConfig}
          emailPassword={emailPassword}
          emailPortValid={emailPortValid}
          emailFormReady={emailFormReady}
          canWriteSettings={canWriteSettings}
          saving={saving}
          savingAuth={savingAuth}
          savingBrand={savingBrand}
          motionEnabled={motionEnabled}
          imageFileNames={imageFileNames}
          onUpdateBrandField={updateBrandField}
          onUpdateHeaderMode={updateHeaderMode}
          onToggleNav={updateNavField}
          onAddBrandLine={addBrandLine}
          onUpdateBrandLine={updateBrandLine}
          onRemoveBrandLine={removeBrandLine}
          onPickImage={pickBrandImage}
          onRegisterImageInput={registerBrandImageInput}
          onImageChange={handleImageChange}
          onClearBrandImage={clearBrandImage}
          onSaveBrand={handleSaveBrand}
          onToggleAuthField={updateAuthField}
          onContactRequirementChange={updateContactRequirement}
          onSaveAuth={handleSaveAuth}
          onUpdateEmailConfig={updateEmailConfig}
          onEmailPasswordChange={setEmailPassword}
          onSaveEmail={handleSaveEmail}
          onTestEmail={handleTestEmail}
          onUpdateAgentField={updateField}
          onSaveAgent={handleSave}
        />
      </div>
    </AdminSectionLayout>
  )
}
