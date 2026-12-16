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

/**
 * U8 Bot 版本配置：budget / approval 表单模型、校验、继承与变更预览
 *
 * 语义（与后端 U7 一致）：
 * - 空值 = 不覆盖，运行时继承部署级全局默认（budget=Settings, approval=AgentConfig）；
 * - 数值字段：token 必须为非负整数，成本/单价必须为非负数；
 * - 审批规则 match 不能重复（同一模式重复配置无法判定生效顺序，直接拒绝）；
 * - 构建产物只包含显式覆盖的键，`mode=inherit`/空灰度比例不落键，避免伪造覆盖。
 */

import type { SupportedLocale } from '@/i18n/config'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'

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
  locale: SupportedLocale,
): number | undefined {
  const value = raw.trim()
  if (!value) return undefined
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) {
    errors.push(translate(locale, 'lib.botConfig.numberRequired', { label }))
    return undefined
  }
  if (parsed < 0) {
    errors.push(translate(locale, 'lib.botConfig.nonNegative', { label }))
    return undefined
  }
  if (integer && !Number.isInteger(parsed)) {
    errors.push(translate(locale, 'lib.botConfig.integerRequired', { label }))
    return undefined
  }
  return parsed
}

function parseCanary(raw: string, errors: string[], locale: SupportedLocale): number | undefined {
  const label = translate(locale, 'lib.botConfig.label.canary')
  const parsed = parseNumber(raw, label, errors, true, locale)
  if (parsed !== undefined && (parsed < 0 || parsed > MAX_CANARY)) {
    errors.push(translate(locale, 'lib.botConfig.canaryRange', { label, max: MAX_CANARY }))
    return undefined
  }
  return parsed
}

/** 预算表单校验：返回可读错误列表（空数组=通过） */
export function validateBudgetForm(form: BudgetForm): string[] {
  const errors: string[] = []
  const locale = resolveClientLocale()
  parseNumber(form.perTurnTokens, translate(locale, 'lib.botConfig.label.perTurnTokens'), errors, true, locale)
  parseNumber(form.perTurnCost, translate(locale, 'lib.botConfig.label.perTurnCost'), errors, false, locale)
  parseNumber(form.sessionTokens, translate(locale, 'lib.botConfig.label.sessionTokens'), errors, true, locale)
  parseNumber(form.sessionCost, translate(locale, 'lib.botConfig.label.sessionCost'), errors, false, locale)
  parseNumber(form.inputPrice, translate(locale, 'lib.botConfig.label.inputPrice'), errors, false, locale)
  parseNumber(form.outputPrice, translate(locale, 'lib.botConfig.label.outputPrice'), errors, false, locale)
  parseCanary(form.canaryPercent, errors, locale)
  if (form.mode === 'inherit' && form.canaryPercent.trim()) {
    errors.push(translate(locale, 'lib.botConfig.inheritCanary'))
  }
  const hasLimit = [form.perTurnTokens, form.perTurnCost, form.sessionTokens, form.sessionCost]
    .some((value) => value.trim() !== '')
  const hasPrice = [form.inputPrice, form.outputPrice].some((value) => value.trim() !== '')
  if (hasPrice && !hasLimit) {
    errors.push(translate(locale, 'lib.botConfig.priceWithoutLimit'))
  }
  return errors
}

/** 审批表单校验：返回可读错误列表（空数组=通过） */
export function validateApprovalForm(form: ApprovalForm): string[] {
  const errors: string[] = []
  const locale = resolveClientLocale()
  parseCanary(form.canaryPercent, errors, locale)
  const seen = new Map<string, ApprovalEffect>()
  form.rules.forEach((rule, index) => {
    const match = rule.match.trim()
    if (!match) {
      errors.push(translate(locale, 'lib.botConfig.ruleMissingMatch', { index: index + 1 }))
      return
    }
    if (match.length > 128) {
      errors.push(translate(locale, 'lib.botConfig.ruleMatchTooLong', { index: index + 1 }))
      return
    }
    if (!['allow', 'ask', 'deny'].includes(rule.effect)) {
      errors.push(translate(locale, 'lib.botConfig.ruleInvalidEffect', { index: index + 1 }))
      return
    }
    const previous = seen.get(match)
    if (previous !== undefined) {
      errors.push(translate(locale, 'lib.botConfig.ruleDuplicate', {
        match,
        previous,
        current: rule.effect,
      }))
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
  const locale = resolveClientLocale()
  const perTurnTokens = parseNumber(form.perTurnTokens, '', [], true, locale)
  const perTurnCost = parseNumber(form.perTurnCost, '', [], false, locale)
  const sessionTokens = parseNumber(form.sessionTokens, '', [], true, locale)
  const sessionCost = parseNumber(form.sessionCost, '', [], false, locale)
  if (perTurnTokens !== undefined) perTurn.tokens = perTurnTokens
  if (perTurnCost !== undefined) perTurn.cost = perTurnCost
  if (sessionTokens !== undefined) session.tokens = sessionTokens
  if (sessionCost !== undefined) session.cost = sessionCost
  if (Object.keys(perTurn).length > 0) budget.per_turn = perTurn
  if (Object.keys(session).length > 0) budget.session = session
  const inputPrice = parseNumber(form.inputPrice, '', [], false, locale)
  const outputPrice = parseNumber(form.outputPrice, '', [], false, locale)
  if (inputPrice !== undefined) budget.input_price_per_1k = inputPrice
  if (outputPrice !== undefined) budget.output_price_per_1k = outputPrice
  if (form.mode !== 'inherit') budget.mode = form.mode
  const canary = parseCanary(form.canaryPercent, [], locale)
  if (form.mode !== 'inherit' && canary !== undefined) budget.canary_percent = canary
  return budget
}

/** 审批表单 -> 版本配置（仅显式覆盖的键） */
export function buildApprovalConfig(form: ApprovalForm): BotApprovalConfigShape {
  const approval: BotApprovalConfigShape = {}
  if (form.mode !== 'inherit') approval.mode = form.mode
  const canary = parseCanary(form.canaryPercent, [], resolveClientLocale())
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

function flatten(prefix: string, value: unknown, out: Map<string, string>, locale: SupportedLocale): void {
  if (value === undefined) return
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    Object.entries(value as Record<string, unknown>).forEach(([key, item]) => {
      flatten(prefix ? `${prefix}.${key}` : key, item, out, locale)
    })
    return
  }
  if (Array.isArray(value)) {
    out.set(prefix, value.length === 0 ? translate(locale, 'lib.botConfig.unsetLabel') : JSON.stringify(value))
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
  const locale = resolveClientLocale()
  const inheritLabel = translate(locale, 'lib.botConfig.inheritLabel')
  const before = new Map<string, string>()
  const after = new Map<string, string>()
  flatten('budget', original?.budget, before, locale)
  flatten('approval', original?.approval, before, locale)
  flatten('budget', next.budget, after, locale)
  flatten('approval', next.approval, after, locale)

  const keys = Array.from(new Set([...before.keys(), ...after.keys()])).sort()
  const changes: OverrideChange[] = []
  keys.forEach((key) => {
    const from = before.get(key)
    const to = after.get(key)
    if (from === to) return
    changes.push({
      key,
      before: from === undefined ? inheritLabel : from,
      after: to === undefined ? inheritLabel : to,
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
  const locale = resolveClientLocale()
  const value = `${inherited}${inheritedSuffix}`
  return translate(locale, 'lib.botConfig.inheritWithValue', {
    label: translate(locale, 'lib.botConfig.inheritLabel'),
    value,
  })
}
