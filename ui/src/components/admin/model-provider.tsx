'use client'

import { useState, useEffect, useCallback } from 'react'
import { deferTask } from '@/lib/defer'
import type { Dispatch, SetStateAction } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { toast } from 'sonner'
import { configApi } from '@/lib/api'
import type { DerivedLLMKind, LLMConfig } from '@/lib/api/types'

/** 配置分区页签(单选,复用OptionGroup按钮组渲染) */
const CONFIG_TABS = [
  { value: 'main', label: '主LLM(执行)' },
  { value: 'planner', label: '规划LLM' },
  { value: 'multimodal', label: '视觉LLM' },
  { value: 'fast', label: '轻量LLM' },
] as const

type ConfigTab = (typeof CONFIG_TABS)[number]['value']

/**
 * 模型供应商配置视图
 *
 * 主LLM: ReAct执行Agent(必配)
 * 派生LLM(可选,独立配置开关): planner规划专用(轻量化降本)/multimodal视觉点击兜底专用/
 * fast轻量任务快档(意图分类/任务分类/检索重排,关闭思考换取时延与成本);
 * 未启用时规划回退主LLM,视觉兜底在主LLM具备图像能力时自动派生轻量化配置,
 * 快档回退planner→主LLM(分级退化,后端启动期告警)
 * 复用现有 configApi.* 接口;api_key为空时不更新(避免误清空密钥)
 */

/** 思考模式选项(与后端ThinkingMode枚举对齐) */
const THINKING_MODE_OPTIONS = [
  { value: 'enabled', label: '开启思考' },
  { value: 'disabled', label: '关闭思考' },
  { value: 'off', label: '不注入参数' },
] as const

/** 思考强度选项(与后端reasoning_effort校验规则对齐) */
const REASONING_EFFORT_OPTIONS = [
  { value: 'low', label: 'low 低' },
  { value: 'medium', label: 'medium 中' },
  { value: 'high', label: 'high 高' },
  { value: 'max', label: 'max 最大' },
  { value: 'xhigh', label: 'xhigh 超高' },
] as const

/** 多模态能力选项(与后端三态supports_image_input对齐) */
const IMAGE_SUPPORT_OPTIONS = [
  { value: 'auto', label: '自动推断' },
  { value: 'true', label: '支持图像' },
  { value: 'false', label: '不支持图像' },
] as const

/** 选项组按钮(单选,选中高亮),用于离散枚举配置项 */
function OptionGroup({
  options,
  value,
  onChange,
}: {
  options: ReadonlyArray<{ value: string; label: string }>
  value: string
  onChange: (value: string) => void
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((opt) => (
        <Button
          key={opt.value}
          type="button"
          size="sm"
          variant={value === opt.value ? 'default' : 'outline'}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </Button>
      ))}
    </div>
  )
}

type FieldChange = (key: keyof LLMConfig, value: string | number | boolean) => void

/** 单份LLM配置的完整字段组(主LLM与派生LLM卡片共用) */
function LLMConfigFields({ value, onChange }: { value: LLMConfig; onChange: FieldChange }) {
  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        <Label>Base URL</Label>
        <Input
          value={value.base_url ?? ''}
          onChange={(e) => onChange('base_url', e.target.value)}
          placeholder="https://api.openai.com/v1"
        />
        <p className="text-xs text-muted-foreground">LLM服务的API基础地址</p>
      </div>

      <div className="space-y-1.5">
        <Label>API Key</Label>
        <Input
          type="password"
          value={value.api_key ?? ''}
          onChange={(e) => onChange('api_key', e.target.value)}
          placeholder="留空表示沿用既有密钥"
        />
        <p className="text-xs text-muted-foreground">
          已保存的密钥不会回显;留空保存时派生配置沿用自身密钥,无则继承主LLM密钥
        </p>
      </div>

      <div className="space-y-1.5">
        <Label>模型名称 (model_name)</Label>
        <Input
          value={value.model_name ?? ''}
          onChange={(e) => onChange('model_name', e.target.value)}
          placeholder="如: gpt-4o"
        />
        <p className="text-xs text-muted-foreground">调用的模型标识符</p>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label>温度 (temperature)</Label>
          <Input
            type="number"
            step="0.1"
            min="0"
            max="2"
            value={value.temperature ?? ''}
            onChange={(e) => onChange('temperature', Number(e.target.value))}
            placeholder="如: 0.7"
          />
          <p className="text-xs text-muted-foreground">采样温度,值越高输出越随机</p>
        </div>

        <div className="space-y-1.5">
          <Label>最大Token数 (max_tokens)</Label>
          <Input
            type="number"
            value={value.max_tokens ?? ''}
            onChange={(e) => onChange('max_tokens', Number(e.target.value))}
            placeholder="如: 4096"
          />
          <p className="text-xs text-muted-foreground">单次响应的最大Token数量</p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label>思考模式 (thinking_mode)</Label>
          <OptionGroup
            options={THINKING_MODE_OPTIONS}
            value={(value.thinking_mode as string) ?? ''}
            onChange={(v) => onChange('thinking_mode', v)}
          />
          <p className="text-xs text-muted-foreground">
            开启时模型先推理后回答;关闭思考仍可能被&ldquo;始终思考&rdquo;类模型忽略;不注入参数用于第三方网关兼容
          </p>
        </div>

        <div className="space-y-1.5">
          <Label>思考强度 (reasoning_effort)</Label>
          <OptionGroup
            options={REASONING_EFFORT_OPTIONS}
            value={(value.reasoning_effort as string) ?? ''}
            onChange={(v) => onChange('reasoning_effort', v)}
          />
          <p className="text-xs text-muted-foreground">
            仅开启思考时生效;GLM-5.3-Flash仅支持low/high/max,不支持的取值由后端运行时自动降级
          </p>
        </div>

        <div className="space-y-1.5">
          <Label>多模态能力 (supports_image_input)</Label>
          <OptionGroup
            options={IMAGE_SUPPORT_OPTIONS}
            value={value.supports_image_input === undefined ? '' : String(value.supports_image_input)}
            onChange={(v) => onChange('supports_image_input', v === 'auto' ? 'auto' : v === 'true')}
          />
          <p className="text-xs text-muted-foreground">
            自动推断=按内置视觉模型注册表判定(推荐);显式指定用于注册表未收录的新模型,冲突时以显式为准并记录告警
          </p>
        </div>
      </div>
    </div>
  )
}

/** 派生LLM配置卡片(独立配置开关+完整字段组),关闭开关后保存即清除回退主LLM */
function DerivedLLMCard({
  title,
  description,
  fallbackHint,
  enabled,
  config,
  saving,
  testing,
  onEnabledChange,
  onFieldChange,
  onSave,
  onTest,
}: {
  title: string
  description: string
  fallbackHint: string
  enabled: boolean
  config: LLMConfig
  saving: boolean
  testing: boolean
  onEnabledChange: (enabled: boolean) => void
  onFieldChange: FieldChange
  onSave: () => void
  onTest: () => void
}) {
  return (
    <div className="space-y-4 rounded-lg border p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h4 className="text-base font-medium">{title}</h4>
          <p className="text-sm text-muted-foreground mt-1">{description}</p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="text-sm text-muted-foreground">独立配置</span>
          <Switch checked={enabled} onCheckedChange={onEnabledChange} />
        </div>
      </div>

      {/* 关闭态展示回退说明(操作按钮常驻,关闭后仍需点击保存才持久化清除) */}
      {!enabled && (
        <p className="text-sm text-muted-foreground rounded-md bg-muted p-3">{fallbackHint}</p>
      )}

      {enabled && <LLMConfigFields value={config} onChange={onFieldChange} />}

      {/* 操作按钮常驻: 关闭开关后点击保存=清除该派生配置回退主LLM(会话级状态不落盘) */}
      <div className="flex justify-end gap-3">
        {enabled && (
          <Button variant="outline" onClick={onTest} disabled={testing || saving}>
            {testing ? '测试中...' : '测试连接'}
          </Button>
        )}
        <Button onClick={onSave} disabled={saving || testing}>
          {saving ? '保存中...' : enabled ? '保存配置' : '保存并清除独立配置'}
        </Button>
      </div>
    </div>
  )
}

export function ModelProvider() {
  const [tab, setTab] = useState<ConfigTab>('main')
  const [config, setConfig] = useState<LLMConfig>({})
  const [plannerEnabled, setPlannerEnabled] = useState(false)
  const [plannerConfig, setPlannerConfig] = useState<LLMConfig>({})
  const [multimodalEnabled, setMultimodalEnabled] = useState(false)
  const [multimodalConfig, setMultimodalConfig] = useState<LLMConfig>({})
  const [fastEnabled, setFastEnabled] = useState(false)
  const [fastConfig, setFastConfig] = useState<LLMConfig>({})
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [cardBusy, setCardBusy] = useState<Record<DerivedLLMKind, { saving: boolean; testing: boolean }>>({
    planner: { saving: false, testing: false },
    multimodal: { saving: false, testing: false },
    fast: { saving: false, testing: false },
  })

  const fetchConfig = useCallback(async () => {
    try {
      setLoading(true)
      // 出于安全考虑,后端返回的api_key可能为空或掩码,前端显示空值
      const [data, derived] = await Promise.all([
        configApi.getLLMConfig(),
        configApi.getDerivedLLMConfigs(),
      ])
      setConfig({ ...data, api_key: '' })
      setPlannerEnabled(!!derived.planner)
      setPlannerConfig(derived.planner ? { ...derived.planner, api_key: '' } : {})
      setMultimodalEnabled(!!derived.multimodal)
      setMultimodalConfig(derived.multimodal ? { ...derived.multimodal, api_key: '' } : {})
      setFastEnabled(!!derived.fast)
      setFastConfig(derived.fast ? { ...derived.fast, api_key: '' } : {})
    } catch {
      toast.error('加载模型配置失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    deferTask(fetchConfig)
  }, [fetchConfig])

  /**
   * 字段更新工厂: 模型名变化时自动将多模态能力重置为"自动推断"。
   * 防御显式声明残留(会话a34fcdc1同类): 切换模型时UI回显旧值(如GLM时代的true)
   * 被原样保存到纯文本模型(DeepSeek)上,导致image_url块直发触发400;
   * 重置为auto后由注册表按新模型名推断,用户仍可显式覆盖。
   */
  const makeFieldUpdater =
    (setter: Dispatch<SetStateAction<LLMConfig>>): FieldChange =>
    (key, value) => {
      setter((prev) => {
        const next = { ...prev, [key]: value }
        if (key === 'model_name' && prev.model_name !== value) {
          next.supports_image_input = 'auto'
        }
        return next
      })
    }

  const updateField = makeFieldUpdater(setConfig)
  const updatePlannerField = makeFieldUpdater(setPlannerConfig)
  const updateMultimodalField = makeFieldUpdater(setMultimodalConfig)
  const updateFastField = makeFieldUpdater(setFastConfig)

  /** 派生配置读写视图(保存/测试共用,新增档位只改这一处) */
  const derivedState: Record<DerivedLLMKind, {
    enabled: boolean
    config: LLMConfig
    setConfig: Dispatch<SetStateAction<LLMConfig>>
  }> = {
    planner: { enabled: plannerEnabled, config: plannerConfig, setConfig: setPlannerConfig },
    multimodal: { enabled: multimodalEnabled, config: multimodalConfig, setConfig: setMultimodalConfig },
    fast: { enabled: fastEnabled, config: fastConfig, setConfig: setFastConfig },
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      // api_key为空时不传,避免误清空后端已保存的密钥
      const payload: LLMConfig = { ...config }
      if (!payload.api_key) {
        delete payload.api_key
      }
      await configApi.updateLLMConfig(payload)
      toast.success('配置已保存')
      // 保存后清空前端api_key输入框
      setConfig((prev) => ({ ...prev, api_key: '' }))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleTestConnection = async () => {
    setTesting(true)
    try {
      // api_key为空时不传,后端自动回退已保存密钥(支持换Key后先测试再保存)
      const payload: LLMConfig = { ...config }
      if (!payload.api_key) {
        delete payload.api_key
      }
      const result = await configApi.testLLMConnection(payload)
      if (result.success) {
        toast.success(result.message)
      } else {
        toast.error(result.message)
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '测试请求失败')
    } finally {
      setTesting(false)
    }
  }

  /** 构造派生配置保存/测试载荷(api_key为空时移除,由后端沿用/继承密钥) */
  const buildDerivedPayload = (cfg: LLMConfig): LLMConfig => {
    const payload: LLMConfig = { ...cfg }
    if (!payload.api_key) {
      delete payload.api_key
    }
    return payload
  }

  const handleSaveDerived = async (kind: DerivedLLMKind) => {
    setCardBusy((prev) => ({ ...prev, [kind]: { ...prev[kind], saving: true } }))
    try {
      const { enabled, config: cfg, setConfig: setDerivedConfig } = derivedState[kind]
      // 关闭独立配置时保存=清除该派生配置(回退主LLM/自动派生)
      const payload = enabled ? buildDerivedPayload(cfg) : null
      await configApi.updateDerivedLLMConfig(kind, payload)
      toast.success(enabled ? '配置已保存' : '已清除独立配置,回退主LLM')
      if (enabled) {
        setDerivedConfig((prev) => ({ ...prev, api_key: '' }))
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '保存失败')
    } finally {
      setCardBusy((prev) => ({ ...prev, [kind]: { ...prev[kind], saving: false } }))
    }
  }

  const handleTestDerived = async (kind: DerivedLLMKind) => {
    setCardBusy((prev) => ({ ...prev, [kind]: { ...prev[kind], testing: true } }))
    try {
      // 注意: api_key为空时后端回退的是主LLM已保存密钥,跨供应商测试请填写密钥
      const cfg = derivedState[kind].config
      const result = await configApi.testLLMConnection(buildDerivedPayload(cfg))
      if (result.success) {
        toast.success(result.message)
      } else {
        toast.error(result.message)
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : '测试请求失败')
    } finally {
      setCardBusy((prev) => ({ ...prev, [kind]: { ...prev[kind], testing: false } }))
    }
  }

  if (loading) {
    return <div className="text-center py-16 text-muted-foreground">加载中...</div>
  }

  return (
    <div className="space-y-6">
      <div>
        <h3 className="text-lg font-medium">模型供应商配置</h3>
        <p className="text-sm text-muted-foreground mt-1">
          配置主LLM与派生LLM(规划/视觉兜底)连接参数,影响所有会话的模型调用
        </p>
      </div>

      <OptionGroup options={CONFIG_TABS} value={tab} onChange={(v) => setTab(v as ConfigTab)} />

      {tab === 'main' && (
        <div className="space-y-4 rounded-lg border p-6">
          <div>
            <h4 className="text-base font-medium">主LLM(执行Agent)</h4>
            <p className="text-sm text-muted-foreground mt-1">
              会话任务执行主力:工具调用与内容生成,规划/视觉未独立配置时也作为回退
            </p>
          </div>

          <LLMConfigFields value={config} onChange={updateField} />

          <div className="flex justify-end gap-3">
            <Button
              variant="outline"
              onClick={handleTestConnection}
              disabled={testing || saving}
            >
              {testing ? '测试中...' : '测试连接'}
            </Button>
            <Button onClick={handleSave} disabled={saving || testing}>
              {saving ? '保存中...' : '保存配置'}
            </Button>
          </div>
        </div>
      )}

      {tab === 'planner' && (
        <DerivedLLMCard
          title="规划LLM(planner)"
          description="任务计划制定专用,建议轻量化配置(关闭思考/低温度)降低规划成本与时延"
          fallbackHint="未启用独立配置:规划阶段直接使用主LLM。如需规划降本提速(如换轻量模型、关闭思考),请打开独立配置开关"
          enabled={plannerEnabled}
          config={plannerConfig}
          saving={cardBusy.planner.saving}
          testing={cardBusy.planner.testing}
          onEnabledChange={setPlannerEnabled}
          onFieldChange={updatePlannerField}
          onSave={() => handleSaveDerived('planner')}
          onTest={() => handleTestDerived('planner')}
        />
      )}

      {tab === 'multimodal' && (
        <DerivedLLMCard
          title="视觉LLM(multimodal)"
          description="浏览器视觉点击(visual_click)截图理解兜底专用,需具备图像输入能力的视觉模型"
          fallbackHint="未启用独立配置:主LLM支持图像输入时自动派生轻量化视觉兜底(复用主模型凭据);主LLM为纯文本时视觉点击降级为不可用。如需主LLM之外独立指定视觉模型(如主LLM为DeepSeek时),请打开独立配置开关"
          enabled={multimodalEnabled}
          config={multimodalConfig}
          saving={cardBusy.multimodal.saving}
          testing={cardBusy.multimodal.testing}
          onEnabledChange={setMultimodalEnabled}
          onFieldChange={updateMultimodalField}
          onSave={() => handleSaveDerived('multimodal')}
          onTest={() => handleTestDerived('multimodal')}
        />
      )}

      {tab === 'fast' && (
        <DerivedLLMCard
          title="轻量LLM(fast)"
          description="意图分类/任务分类/检索重排等小输出高频调用专用,建议关闭思考并压低推理强度与输出上限"
          fallbackHint="未启用独立配置:轻量任务回退规划档→主LLM,分级路由退化为单模型(无降本提速收益,后端启动期会告警)。如需让分级路由真正生效,请打开独立配置开关"
          enabled={fastEnabled}
          config={fastConfig}
          saving={cardBusy.fast.saving}
          testing={cardBusy.fast.testing}
          onEnabledChange={setFastEnabled}
          onFieldChange={updateFastField}
          onSave={() => handleSaveDerived('fast')}
          onTest={() => handleTestDerived('fast')}
        />
      )}
    </div>
  )
}
