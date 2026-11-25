'use client'

import { useState, useEffect, useCallback } from 'react'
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
import { Bot, Palette, PanelLeft, ShieldCheck } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { toast } from 'sonner'
import { configApi, systemSettingsApi } from '@/lib/api'
import { useAuth } from '@/providers/auth-provider'
import { useAppSettings } from '@/providers/app-settings-provider'
import type { AgentConfig, AuthConfig } from '@/lib/api/types'
import type {
  AppHeaderMode,
  LoginBrandLine,
  LoginBrandLineStyle,
  NavVisibility,
  UiSettings,
} from '@/lib/api'

/** LOGO/Banner 体积上限(与后端校验保持一致): 512KB */
const MAX_LOGO_BYTES = 512 * 1024

/** 侧边栏标题样式选项 */
const HEADER_MODE_OPTIONS: { value: AppHeaderMode; label: string }[] = [
  { value: 'icon', label: '图标 + 文字' },
  { value: 'banner', label: 'Banner 图片' },
]

/** 可上传的图片字段(LOGO/Banner 的浅色与深色版本) */
type BrandImageKey = 'app_logo' | 'app_logo_dark' | 'app_banner' | 'app_banner_dark'

/** 登录页标语行样式选项与展示名 */
const LOGIN_LINE_STYLE_OPTIONS: { value: LoginBrandLineStyle; label: string }[] = [
  { value: 'default', label: '常规' },
  { value: 'subtle', label: '弱化' },
  { value: 'accent', label: '强调' },
]

/** 登录页标语最大行数(与后端校验一致) */
const LOGIN_BRAND_LINES_MAX = 6

/** 对话提炼为技能的模式 */
type SkillExtractionMode = 'off' | 'auto' | 'manual'

const SKILL_EXTRACTION_OPTIONS: { value: SkillExtractionMode; label: string }[] = [
  { value: 'off', label: '关闭' },
  { value: 'auto', label: '自动' },
  { value: 'manual', label: '手动' },
]

const SKILL_EXTRACTION_HINTS: Record<SkillExtractionMode, string> = {
  off: '不自动判定，也不在回答下方展示手动提炼入口',
  auto: '由模型判断回答是否值得沉淀，值得时自动提示提炼，并保留手动入口',
  manual: '不做自动判定，仅在回答下方保留「存为技能」入口，由用户主动触发',
}

/**
 * 侧边栏显隐开关
 *
 * 分组与左侧面板(工作区 / 协作 / 更多)保持一致:
 * - nav:     顶层入口开关(NavVisibility 的一级字段)
 * - more:    「更多」菜单内的子项开关(NavVisibility.more_items)
 */
type NavToggle =
  | { scope: 'nav'; key: keyof Omit<NavVisibility, 'more_items'> }
  | { scope: 'more'; key: string }

/** 侧边栏显示分组(与 left-panel 的新结构一一对应; 无 toggle 的条目为常驻入口) */
const NAV_GROUPS: {
  title: string
  items: { label: string; desc: string; toggle?: NavToggle }[]
}[] = [
  {
    title: '工作区',
    items: [
      { label: '新建任务', desc: '回到首页发起新任务' },
      { label: '自动化任务', desc: '例程、任务模板与执行历史' },
      { label: '知识库', desc: '知识库管理与检索入口', toggle: { scope: 'nav', key: 'knowledge' } },
      { label: '技能', desc: '技能中心入口', toggle: { scope: 'nav', key: 'skills' } },
    ],
  },
  {
    title: '协作',
    items: [
      { label: 'Bot 群聊', desc: 'Bot 群聊与入站协议' },
      { label: '我的服务', desc: '我的服务（MCP/A2A 接入）' },
      {
        label: '我的记忆',
        desc: '记忆入口（旧版布局下位于「更多」菜单）',
        toggle: { scope: 'more', key: 'memory' },
      },
    ],
  },
  {
    title: '更多',
    items: [
      { label: '更多入口', desc: '控制「更多」菜单整体显隐', toggle: { scope: 'nav', key: 'more' } },
      { label: '插件', desc: '插件入口（暂未开放页面）', toggle: { scope: 'nav', key: 'plugins' } },
    ],
  },
]

/** 通用配置左侧标签页 */
type ConfigTabKey = 'brand' | 'nav' | 'auth' | 'agent'

const CONFIG_TABS: { key: ConfigTabKey; label: string; icon: LucideIcon }[] = [
  { key: 'brand', label: '平台品牌', icon: Palette },
  { key: 'nav', label: '侧边栏显示', icon: PanelLeft },
  { key: 'auth', label: '登录方式', icon: ShieldCheck },
  { key: 'agent', label: 'Agent 通用配置', icon: Bot },
]

/**
 * 通用配置视图
 *
 * Agent通用参数配置: max_iterations/max_retries/max_search_results/技能提炼模式
 * 登录方式配置: 统一身份认证(SSO) / 手机号密码 启用开关(仅超级管理员可改)
 * 复用现有 configApi.getAgentConfig() / configApi.updateAgentConfig() / configApi.*AuthConfig()
 */
export function GeneralConfig() {
  const { user } = useAuth()
  const { refresh: refreshAppSettings } = useAppSettings()
  const isSuperAdmin = user?.role === 'super_admin'
  const [config, setConfig] = useState<AgentConfig>({})
  const [authConfig, setAuthConfig] = useState<AuthConfig>({
    sso_enabled: true,
    password_enabled: true,
  })
  // 平台品牌/侧边栏显隐(仅超级管理员可读写, DB > config.yaml > 代码默认值)
  const [brand, setBrand] = useState<UiSettings | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [savingAuth, setSavingAuth] = useState(false)
  const [savingBrand, setSavingBrand] = useState(false)
  // 左侧标签页: 默认平台品牌, 权限延迟就绪时回退到当前可用标签
  const [activeTab, setActiveTab] = useState<ConfigTabKey>('brand')
  const visibleTabs = CONFIG_TABS.filter((tab) => isSuperAdmin || tab.key === 'agent')
  const currentTab = visibleTabs.some((tab) => tab.key === activeTab) ? activeTab : visibleTabs[0].key

  const fetchConfig = useCallback(async () => {
    try {
      setLoading(true)
      const data = await configApi.getAgentConfig()
      setConfig(data || {})
      // 登录方式/平台品牌/侧边栏显隐仅超级管理员可修改,其他管理员不请求
      if (isSuperAdmin) {
        const authData = await configApi.getAuthConfig()
        if (authData) setAuthConfig(authData)
        const settings = await systemSettingsApi.getAdmin()
        if (settings?.effective) setBrand(settings.effective)
      }
    } catch {
      toast.error('加载通用配置失败')
    } finally {
      setLoading(false)
    }
  }, [isSuperAdmin])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 初始化加载配置是合法的一次性同步
    fetchConfig()
  }, [fetchConfig])

  const handleSave = async () => {
    setSaving(true)
    try {
      await configApi.updateAgentConfig(config)
      toast.success('配置已保存')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleSaveAuth = async () => {
    setSavingAuth(true)
    try {
      const updated = await configApi.updateAuthConfig(authConfig)
      if (updated) setAuthConfig(updated)
      toast.success('登录方式已保存')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存登录方式失败')
    } finally {
      setSavingAuth(false)
    }
  }

  const updateField = (key: keyof AgentConfig, value: string | number) => {
    setConfig((prev) => ({ ...prev, [key]: value }))
  }

  const updateAuthField = (key: keyof AuthConfig, value: boolean) => {
    setAuthConfig((prev) => ({ ...prev, [key]: value }))
  }

  const updateBrandField = (key: 'app_name' | 'app_nickname' | 'app_creator', value: string) => {
    setBrand((prev) => (prev ? { ...prev, [key]: value } : prev))
  }

  const updateNavField = (key: keyof Omit<NavVisibility, 'more_items'>, value: boolean) => {
    setBrand((prev) => (prev ? { ...prev, nav: { ...prev.nav, [key]: value } } : prev))
  }

  const updateMoreItem = (key: string, value: boolean) => {
    setBrand((prev) =>
      prev ? { ...prev, nav: { ...prev.nav, more_items: { ...prev.nav.more_items, [key]: value } } } : prev
    )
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
      toast.error('请选择图片文件')
      return
    }
    if (file.size > MAX_LOGO_BYTES) {
      toast.error(`${label}图片不能超过 512KB`)
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : ''
      setBrand((prev) => (prev ? { ...prev, [key]: result } : prev))
    }
    reader.onerror = () => toast.error(`读取${label}图片失败`)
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
              alt={`${label} 预览`}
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
              未上传
            </div>
          )}
          <div className="flex items-center gap-2">
            <Input
              type="file"
              accept="image/*"
              onChange={handleImageChange(key, label)}
              className="max-w-[240px] cursor-pointer"
            />
            {value && (
              <Button
                variant="ghost"
                onClick={() => setBrand((prev) => (prev ? { ...prev, [key]: '' } : prev))}
              >
                清除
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
      toast.success('平台设置已保存')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存平台设置失败')
    } finally {
      setSavingBrand(false)
    }
  }

  if (loading) {
    return <div className="text-center py-16 text-muted-foreground">加载中...</div>
  }

  return (
    <div className="flex items-start gap-4 md:gap-6">
      {/* 左侧竖向标签: 点击切换右侧内容 */}
      <nav
        aria-label="通用配置分类"
        className="flex w-40 shrink-0 flex-col gap-1 md:sticky md:top-4 md:w-52"
      >
        {visibleTabs.map((tab) => {
          const Icon = tab.icon
          const active = currentTab === tab.key
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              aria-current={active ? 'page' : undefined}
              className={`flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors cursor-pointer ${
                active
                  ? 'bg-muted font-medium text-foreground'
                  : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {tab.label}
            </button>
          )
        })}
      </nav>

      {/* 右侧内容: 仅渲染当前标签页 */}
      <div className="min-w-0 flex-1 space-y-8">
      {currentTab === 'brand' && isSuperAdmin && brand && (
        <div className="space-y-4">
          <div>
            <h3 className="text-lg font-medium">平台品牌</h3>
            <p className="text-sm text-muted-foreground mt-1">
              平台名称、智能体昵称与 LOGO 同步用于登录页、侧边栏、首页与智能体身份提示词(数据库配置优先于 config.yaml 与代码默认值)
            </p>
          </div>

          <div className="space-y-4 rounded-lg border p-6">
            <div className="space-y-1.5">
              <Label htmlFor="platform-name">平台名称</Label>
              <Input
                id="platform-name"
                value={brand.app_name}
                maxLength={64}
                onChange={(e) => updateBrandField('app_name', e.target.value)}
                placeholder="如: 项目名称"
              />
              <p className="text-xs text-muted-foreground">
                留空保存将回退到 config.yaml / APP_NAME 默认值
              </p>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="agent-nickname">智能体昵称</Label>
              <Input
                id="agent-nickname"
                value={brand.app_nickname}
                maxLength={64}
                onChange={(e) => updateBrandField('app_nickname', e.target.value)}
                placeholder="如: 项目名称简写"
              />
              <p className="text-xs text-muted-foreground">
                对话回复标题行展示的智能体名称, 留空回退到 config.yaml / APP_NICKNAME 默认值
              </p>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="platform-creator">创建方名称</Label>
              <Input
                id="platform-creator"
                value={brand.app_creator}
                maxLength={64}
                onChange={(e) => updateBrandField('app_creator', e.target.value)}
                placeholder="如: ICtrlCV"
              />
              <p className="text-xs text-muted-foreground">用于系统提示词中的身份来源说明</p>
            </div>

            {renderImagePicker(
              'app_logo',
              '浅色模式 LOGO',
              '支持 PNG/JPG/SVG/WebP,建议正方形,大小不超过 512KB',
              'logo'
            )}

            {renderImagePicker(
              'app_logo_dark',
              '深色模式 LOGO（可选）',
              '深色外观下自动切换使用, 未上传时沿用浅色 LOGO',
              'logo'
            )}

            <div className="space-y-3 border-t pt-4">
              <div className="space-y-1">
                <Label>登录页标语</Label>
                <p className="text-xs text-muted-foreground">
                  展示在登录页平台名称下方, 每行一段; 可选择常规/弱化/强调样式, 最多 {LOGIN_BRAND_LINES_MAX} 行
                </p>
              </div>

              <div className="space-y-2">
                {brand.login_brand_lines.map((line, index) => (
                  <div key={index} className="flex items-center gap-2">
                    <Input
                      value={line.text}
                      maxLength={200}
                      placeholder="请输入标语内容"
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
                          placeholder={
                            LOGIN_LINE_STYLE_OPTIONS.find((o) => o.value === line.style)?.label ??
                            '样式'
                          }
                        />
                      </SelectTrigger>
                      <SelectContent>
                        {LOGIN_LINE_STYLE_OPTIONS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <Button
                      variant="ghost"
                      onClick={() => removeBrandLine(index)}
                      disabled={brand.login_brand_lines.length <= 1}
                    >
                      删除
                    </Button>
                  </div>
                ))}
              </div>

              <Button
                variant="outline"
                onClick={addBrandLine}
                disabled={brand.login_brand_lines.length >= LOGIN_BRAND_LINES_MAX}
              >
                添加一行
              </Button>
            </div>

            <div className="space-y-2 border-t pt-4">
              <Label>侧边栏标题样式</Label>
              <SegmentedControl
                options={HEADER_MODE_OPTIONS}
                value={brand.app_header_mode}
                onChange={(value) => setBrand((prev) => (prev ? { ...prev, app_header_mode: value } : prev))}
                ariaLabel="侧边栏标题样式"
              />
              <p className="text-xs text-muted-foreground">
                {brand.app_header_mode === 'banner'
                  ? '展示单张 Banner 图片, 按图片原始宽高比自适应标题栏'
                  : '展示平台 LOGO 与平台名称'}
              </p>
            </div>

            {brand.app_header_mode === 'banner' && (
              <div className="space-y-4 border-t pt-4">
                {renderImagePicker(
                  'app_banner',
                  '浅色模式 Banner',
                  '建议使用横向图片(如 4:1), 未上传时回退为图标 + 文字, 大小不超过 512KB',
                  'banner'
                )}

                {renderImagePicker(
                  'app_banner_dark',
                  '深色模式 Banner（可选）',
                  '深色外观下自动切换使用, 未上传时沿用浅色 Banner',
                  'banner'
                )}
              </div>
            )}
          </div>

          <div className="flex justify-end">
            <Button onClick={handleSaveBrand} disabled={savingBrand}>
              {savingBrand ? '保存中...' : '保存平台设置'}
            </Button>
          </div>
        </div>
      )}

      {currentTab === 'nav' && isSuperAdmin && brand && (
        <div className="space-y-4">
          <div>
            <h3 className="text-lg font-medium">侧边栏显示</h3>
            <p className="text-sm text-muted-foreground mt-1">
              控制左侧功能入口的显示与隐藏(对所有用户生效), 分组与侧边栏实际结构保持一致
            </p>
          </div>

          <div className="space-y-6 rounded-lg border p-6">
            {NAV_GROUPS.map((group) => (
              <div key={group.title} className="space-y-4">
                <h4 className="text-xs font-medium tracking-wide text-muted-foreground">
                  {group.title}
                </h4>
                {group.items.map((item) => {
                  const toggle = item.toggle
                  return (
                    <div key={item.label} className="flex items-start justify-between gap-4">
                      <div className="space-y-1">
                        <Label>{item.label}</Label>
                        <p className="text-xs text-muted-foreground">{item.desc}</p>
                      </div>
                      {toggle ? (
                        <Switch
                          checked={
                            toggle.scope === 'nav'
                              ? brand.nav[toggle.key]
                              : brand.nav.more_items[toggle.key] ?? true
                          }
                          onCheckedChange={(checked) =>
                            toggle.scope === 'nav'
                              ? updateNavField(toggle.key, checked)
                              : updateMoreItem(toggle.key, checked)
                          }
                        />
                      ) : (
                        <span className="shrink-0 pt-1 text-xs text-muted-foreground">
                          常驻显示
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
              {savingBrand ? '保存中...' : '保存侧边栏设置'}
            </Button>
          </div>
        </div>
      )}

      {currentTab === 'auth' && isSuperAdmin && (
        <div className="space-y-4">
          <div>
            <h3 className="text-lg font-medium">登录方式</h3>
            <p className="text-sm text-muted-foreground mt-1">
              控制登录页可用的登录方式,关闭后前端隐藏入口且后端拒绝该方式的登录请求
            </p>
          </div>

          <div className="space-y-4 rounded-lg border p-6">
            <div className="flex items-start justify-between gap-4">
              <div className="space-y-1">
                <Label htmlFor="login-sso">统一身份认证</Label>
                <p className="text-xs text-muted-foreground">
                  统一身份认证(OIDC) SSO 登录
                </p>
              </div>
              <Switch
                id="login-sso"
                checked={authConfig.sso_enabled}
                disabled={savingAuth || (authConfig.sso_enabled && !authConfig.password_enabled)}
                onCheckedChange={(checked) => updateAuthField('sso_enabled', checked)}
              />
            </div>

            <div className="flex items-start justify-between gap-4">
              <div className="space-y-1">
                <Label htmlFor="login-password">手机号密码登录</Label>
                <p className="text-xs text-muted-foreground">
                  使用手机号+密码登录(需管理员预先初始化密码)
                </p>
              </div>
              <Switch
                id="login-password"
                checked={authConfig.password_enabled}
                disabled={savingAuth || (authConfig.password_enabled && !authConfig.sso_enabled)}
                onCheckedChange={(checked) => updateAuthField('password_enabled', checked)}
              />
            </div>

            <p className="text-xs text-muted-foreground">
              至少需保留一种登录方式;关闭某种方式前请确认仍有可用入口
            </p>
          </div>

          <div className="flex justify-end">
            <Button onClick={handleSaveAuth} disabled={savingAuth}>
              {savingAuth ? '保存中...' : '保存登录方式'}
            </Button>
          </div>
        </div>
      )}

      <div className={currentTab === 'agent' ? '' : 'hidden'}>
        <h3 className="text-lg font-medium">Agent 通用配置</h3>
        <p className="text-sm text-muted-foreground mt-1">
          配置智能体的运行参数,影响所有会话的任务执行行为
        </p>
      </div>

      <div className={currentTab === 'agent' ? 'space-y-4 rounded-lg border p-6' : 'hidden'}>
        <div className="space-y-1.5">
          <Label>最大迭代次数 (max_iterations)</Label>
          <Input
            type="number"
            value={config.max_iterations ?? ''}
            onChange={(e) => updateField('max_iterations', Number(e.target.value))}
            placeholder="如: 10"
          />
          <p className="text-xs text-muted-foreground">
            智能体单次任务的最大思考-执行循环次数
          </p>
        </div>

        <div className="space-y-1.5">
          <Label>最大重试次数 (max_retries)</Label>
          <Input
            type="number"
            value={config.max_retries ?? ''}
            onChange={(e) => updateField('max_retries', Number(e.target.value))}
            placeholder="如: 3"
          />
          <p className="text-xs text-muted-foreground">
            工具调用失败后的重试次数上限
          </p>
        </div>

        <div className="space-y-1.5">
          <Label>最大搜索结果数 (max_search_results)</Label>
          <Input
            type="number"
            value={config.max_search_results ?? ''}
            onChange={(e) => updateField('max_search_results', Number(e.target.value))}
            placeholder="如: 5"
          />
          <p className="text-xs text-muted-foreground">
            搜索类工具单次返回的结果数量上限
          </p>
        </div>

        <div className="space-y-2 border-t pt-4">
          <Label>对话提炼为技能 (skill_extraction_mode)</Label>
          <SegmentedControl
            options={SKILL_EXTRACTION_OPTIONS}
            value={(config.skill_extraction_mode as SkillExtractionMode) || 'auto'}
            onChange={(value) => updateField('skill_extraction_mode', value)}
            ariaLabel="对话提炼为技能模式"
          />
          <p className="text-xs text-muted-foreground">
            {SKILL_EXTRACTION_HINTS[(config.skill_extraction_mode as SkillExtractionMode) || 'auto']}
          </p>
        </div>
      </div>

      <div className={currentTab === 'agent' ? 'flex justify-end' : 'hidden'}>
        <Button onClick={handleSave} disabled={saving}>
          {saving ? '保存中...' : '保存配置'}
        </Button>
      </div>
      </div>
    </div>
  )
}
