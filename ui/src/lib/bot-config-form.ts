/**
 * U8 Bot 版本配置：budget / approval 表单模型、校验、继承与变更预览
 *
 * 语义（与后端 U7 一致）：
 * - 空值 = 不覆盖，运行时继承部署级全局默认（budget=Settings, approval=AgentConfig）；
 * - 数值字段：token 必须为非负整数，成本/单价必须为非负数；
 * - 审批规则 match 不能重复（同一模式重复配置无法判定生效顺序，直接拒绝）；
 * - 构建产物只包含显式覆盖的键，`mode=inherit`/空灰度比例不落键，避免伪造覆盖。
 */

export type BudgetMode = 'inherit' | 'observe' | 'enforce'
export type ApprovalMode = 'inherit' | 'ask' | 'deny' | 'allow'
export type ApprovalEffect = 'allow' | 'ask' | 'deny'

export interface BotBudgetConfigShape {
  per_turn?: Record<string, number>
  session?: Record<string, number>
  mode?: string
  canary_percent?: number
  input_price_per_1k?: number
  output_price_per_1k?: number
  on_exceed?: string
  [key: string]: unknown
}

export interface BotApprovalRuleShape {
  match: string
  effect: ApprovalEffect
}

export interface BotApprovalConfigShape {
  mode?: string
  rules?: BotApprovalRuleShape[]
  canary_percent?: number
  [key: string]: unknown
}

export interface RuntimeDefaults {
  budget: {
    enabled: boolean
    mode: string
    canary_percent: number
    soft_ratio: number
    per_turn: { tokens: number; cost: number }
    session: { tokens: number; cost: number }
    input_price_per_1k: number
    output_price_per_1k: number
  }
  approval: {
    mode: string
    canary_percent: number
    enforce_tools: string[]
  }
}

export const EMPTY_RUNTIME_DEFAULTS: RuntimeDefaults = {
  budget: {
    enabled: false,
    mode: 'observe',
    canary_percent: 0,
    soft_ratio: 0.75,
    per_turn: { tokens: 0, cost: 0 },
    session: { tokens: 0, cost: 0 },
    input_price_per_1k: 0,
    output_price_per_1k: 0,
  },
  approval: { mode: 'off', canary_percent: 0, enforce_tools: [] },
}

export interface BudgetForm {
  perTurnTokens: string
  perTurnCost: string
  sessionTokens: string
  sessionCost: string
  inputPrice: string
  outputPrice: string
  mode: BudgetMode
  canaryPercent: string
}

export interface ApprovalRuleForm {
  match: string
  effect: ApprovalEffect
}

export interface ApprovalForm {
  mode: ApprovalMode
  canaryPercent: string
  rules: ApprovalRuleForm[]
}

export const EMPTY_BUDGET_FORM: BudgetForm = {
  perTurnTokens: '',
  perTurnCost: '',
  sessionTokens: '',
  sessionCost: '',
  inputPrice: '',
  outputPrice: '',
  mode: 'inherit',
  canaryPercent: '',
}

export const EMPTY_APPROVAL_FORM: ApprovalForm = {
  mode: 'inherit',
  canaryPercent: '',
  rules: [],
}

const MAX_CANARY = 100

const text = (value: unknown): string =>
  value === null || value === undefined ? '' : String(value)

/** 版本配置 -> 预算表单（未覆盖的键保持空串，表示继承全局） */
export function budgetFormFromConfig(config: Record<string, unknown> | undefined): BudgetForm {
  const budget = (config?.budget || {}) as BotBudgetConfigShape
  const perTurn = budget.per_turn || {}
  const session = budget.session || {}
  const mode = budget.mode
  return {
    perTurnTokens: 'tokens' in perTurn ? text(perTurn.tokens) : '',
    perTurnCost: 'cost' in perTurn ? text(perTurn.cost) : '',
    sessionTokens: 'tokens' in session ? text(session.tokens) : '',
    sessionCost: 'cost' in session ? text(session.cost) : '',
    inputPrice: text(budget.input_price_per_1k),
    outputPrice: text(budget.output_price_per_1k),
    mode: mode === 'observe' || mode === 'enforce' ? mode : 'inherit',
    canaryPercent: text(budget.canary_percent),
  }
}

/** 版本配置 -> 审批表单 */
export function approvalFormFromConfig(
  config: Record<string, unknown> | undefined,
): ApprovalForm {
  const approval = (config?.approval || {}) as BotApprovalConfigShape
  const mode = approval.mode
  const rules = Array.isArray(approval.rules) ? approval.rules : []
  return {
    mode: mode === 'ask' || mode === 'deny' || mode === 'allow' ? mode : 'inherit',
    canaryPercent: text(approval.canary_percent),
    rules: rules.map((rule) => ({
      match: text(rule?.match),
      effect: (rule?.effect === 'allow' || rule?.effect === 'deny' ? rule.effect : 'ask'),
    })),
  }
}

function parseNumber(
  raw: string,
  label: string,
  errors: string[],
  integer: boolean,
): number | undefined {
  const value = raw.trim()
  if (!value) return undefined
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) {
    errors.push(`${label}必须是数字`)
    return undefined
  }
  if (parsed < 0) {
    errors.push(`${label}必须为非负数`)
    return undefined
  }
  if (integer && !Number.isInteger(parsed)) {
    errors.push(`${label}必须为整数`)
    return undefined
  }
  return parsed
}

function parseCanary(raw: string, errors: string[]): number | undefined {
  const parsed = parseNumber(raw, '灰度比例', errors, true)
  if (parsed !== undefined && (parsed < 0 || parsed > MAX_CANARY)) {
    errors.push(`灰度比例必须在 0-${MAX_CANARY} 之间`)
    return undefined
  }
  return parsed
}

/** 预算表单校验：返回可读错误列表（空数组=通过） */
export function validateBudgetForm(form: BudgetForm): string[] {
  const errors: string[] = []
  parseNumber(form.perTurnTokens, '单次 token 上限', errors, true)
  parseNumber(form.perTurnCost, '单次成本上限', errors, false)
  parseNumber(form.sessionTokens, '会话 token 上限', errors, true)
  parseNumber(form.sessionCost, '会话成本上限', errors, false)
  parseNumber(form.inputPrice, '输入单价', errors, false)
  parseNumber(form.outputPrice, '输出单价', errors, false)
  parseCanary(form.canaryPercent, errors)
  if (form.mode === 'inherit' && form.canaryPercent.trim()) {
    errors.push('执行模式为“继承”时不能单独设置灰度比例（否则无法判定中断语义）')
  }
  const hasLimit = [form.perTurnTokens, form.perTurnCost, form.sessionTokens, form.sessionCost]
    .some((value) => value.trim() !== '')
  const hasPrice = [form.inputPrice, form.outputPrice].some((value) => value.trim() !== '')
  if (hasPrice && !hasLimit) {
    errors.push('仅设置单价而不设置任何上限时预算不会生效，请补充单次或会话上限')
  }
  return errors
}

/** 审批表单校验：返回可读错误列表（空数组=通过） */
export function validateApprovalForm(form: ApprovalForm): string[] {
  const errors: string[] = []
  parseCanary(form.canaryPercent, errors)
  const seen = new Map<string, ApprovalEffect>()
  form.rules.forEach((rule, index) => {
    const match = rule.match.trim()
    if (!match) {
      errors.push(`第 ${index + 1} 条审批规则缺少匹配模式`)
      return
    }
    if (match.length > 128) {
      errors.push(`第 ${index + 1} 条审批规则匹配模式超过 128 字符`)
      return
    }
    if (!['allow', 'ask', 'deny'].includes(rule.effect)) {
      errors.push(`第 ${index + 1} 条审批规则效果非法`)
      return
    }
    const previous = seen.get(match)
    if (previous !== undefined) {
      errors.push(`审批规则匹配模式“${match}”重复（${previous} / ${rule.effect}），无法判定生效顺序`)
      return
    }
    seen.set(match, rule.effect)
  })
  return errors
}

/** 预算表单 -> 版本配置（仅显式覆盖的键） */
export function buildBudgetConfig(form: BudgetForm): BotBudgetConfigShape {
  const budget: BotBudgetConfigShape = {}
  const perTurn: Record<string, number> = {}
  const session: Record<string, number> = {}
  const perTurnTokens = parseNumber(form.perTurnTokens, '', [], true)
  const perTurnCost = parseNumber(form.perTurnCost, '', [], false)
  const sessionTokens = parseNumber(form.sessionTokens, '', [], true)
  const sessionCost = parseNumber(form.sessionCost, '', [], false)
  if (perTurnTokens !== undefined) perTurn.tokens = perTurnTokens
  if (perTurnCost !== undefined) perTurn.cost = perTurnCost
  if (sessionTokens !== undefined) session.tokens = sessionTokens
  if (sessionCost !== undefined) session.cost = sessionCost
  if (Object.keys(perTurn).length > 0) budget.per_turn = perTurn
  if (Object.keys(session).length > 0) budget.session = session
  const inputPrice = parseNumber(form.inputPrice, '', [], false)
  const outputPrice = parseNumber(form.outputPrice, '', [], false)
  if (inputPrice !== undefined) budget.input_price_per_1k = inputPrice
  if (outputPrice !== undefined) budget.output_price_per_1k = outputPrice
  if (form.mode !== 'inherit') budget.mode = form.mode
  const canary = parseCanary(form.canaryPercent, [])
  if (form.mode !== 'inherit' && canary !== undefined) budget.canary_percent = canary
  return budget
}

/** 审批表单 -> 版本配置（仅显式覆盖的键） */
export function buildApprovalConfig(form: ApprovalForm): BotApprovalConfigShape {
  const approval: BotApprovalConfigShape = {}
  if (form.mode !== 'inherit') approval.mode = form.mode
  const canary = parseCanary(form.canaryPercent, [])
  if (canary !== undefined) approval.canary_percent = canary
  const rules = form.rules
    .filter((rule) => rule.match.trim())
    .map((rule) => ({ match: rule.match.trim(), effect: rule.effect }))
  if (rules.length > 0) approval.rules = rules
  return approval
}

export interface OverrideChange {
  key: string
  before: string
  after: string
}

const INHERIT_LABEL = '继承自全局'
const UNSET_LABEL = '未设置'

function flatten(prefix: string, value: unknown, out: Map<string, string>): void {
  if (value === undefined) return
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    Object.entries(value as Record<string, unknown>).forEach(([key, item]) => {
      flatten(prefix ? `${prefix}.${key}` : key, item, out)
    })
    return
  }
  if (Array.isArray(value)) {
    out.set(prefix, value.length === 0 ? UNSET_LABEL : JSON.stringify(value))
    return
  }
  out.set(prefix, String(value))
}

/**
 * 变更预览：对比原配置与本轮构建结果，列出将要改动的键
 * before 为空显示“继承自全局”，便于保存前确认影响面。
 */
export function diffRuntimeConfig(
  original: Record<string, unknown> | undefined,
  next: { budget: BotBudgetConfigShape; approval: BotApprovalConfigShape },
): OverrideChange[] {
  const before = new Map<string, string>()
  const after = new Map<string, string>()
  flatten('budget', original?.budget, before)
  flatten('approval', original?.approval, before)
  flatten('budget', next.budget, after)
  flatten('approval', next.approval, after)

  const keys = Array.from(new Set([...before.keys(), ...after.keys()])).sort()
  const changes: OverrideChange[] = []
  keys.forEach((key) => {
    const from = before.get(key)
    const to = after.get(key)
    if (from === to) return
    changes.push({
      key,
      before: from === undefined ? INHERIT_LABEL : from,
      after: to === undefined ? INHERIT_LABEL : to,
    })
  })
  return changes
}

/** 字段回显文案：有覆盖显示自身值，无覆盖显示“继承自全局（值）” */
export function displayWithInheritance(
  override: string,
  inherited: string | number | boolean,
  inheritedSuffix = '',
): string {
  if (override.trim() !== '') return override
  const value = `${inherited}${inheritedSuffix}`
  return `${INHERIT_LABEL}（${value}）`
}
