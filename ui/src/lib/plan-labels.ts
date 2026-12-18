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
 * 计划与权益的本地化键映射（纯函数）
 *
 * 内置计划与已知权益键映射到 `@/i18n` 文案；未知键返回 null，由调用方回退显示原值。
 */
import type { MessageKey } from '@/i18n/types'

const BUILTIN_PLAN_SLUGS: Record<string, string> = {
  free: 'free',
  pro: 'pro',
  max: 'max',
  ultra: 'ultra',
  'signup gift': 'signup_gift',
}

/** 计划名称预设下拉项 */
export const PLAN_NAME_PRESETS = ['Free', 'Pro', 'Max', 'Ultra'] as const

/** 模型档位可选值（由低到高） */
export const MODEL_TIER_VALUES = ['basic', 'standard', 'advanced', 'premium'] as const

/** 计划权益字段定义（新建计划时预置的可配置项） */
export type PlanEntitlementFieldDef = {
  key: string
  kind: 'int' | 'string'
  defaultValue: string
}

/** 新建计划默认权益字段（容量/能力/积分） */
export const PLAN_ENTITLEMENT_FIELD_DEFS: readonly PlanEntitlementFieldDef[] = [
  { key: 'storage.bytes', kind: 'int', defaultValue: String(2 * 1024 * 1024 * 1024) },
  { key: 'models.tier', kind: 'string', defaultValue: 'basic' },
  { key: 'sessions.concurrent', kind: 'int', defaultValue: '1' },
  { key: 'bots.max', kind: 'int', defaultValue: '3' },
  { key: 'mcp.platform_servers.max', kind: 'int', defaultValue: '1' },
  { key: 'credits.monthly', kind: 'int', defaultValue: '0' },
  { key: 'credits.period_days', kind: 'int', defaultValue: '0' },
  { key: 'credits.token_rate', kind: 'int', defaultValue: '1000' },
  { key: 'credits.signup_grant', kind: 'int', defaultValue: '0' },
  { key: 'credits.signup_valid_days', kind: 'int', defaultValue: '30' },
]

export type ModelTierValue = (typeof MODEL_TIER_VALUES)[number]

const ENTITLEMENT_LABEL_KEYS: Record<string, MessageKey> = {
  'storage.bytes': 'admin.identity.plans.entitlementStorageBytes',
  'models.tier': 'admin.identity.plans.entitlementModelsTier',
  'sessions.concurrent': 'admin.identity.plans.entitlementSessionsConcurrent',
  'bots.max': 'admin.identity.plans.entitlementBotsMax',
  'mcp.platform_servers.max': 'admin.identity.plans.entitlementMcpPlatformServersMax',
  'credits.monthly': 'admin.identity.plans.entitlementCreditsMonthly',
  'credits.signup_grant': 'admin.identity.plans.entitlementCreditsSignupGrant',
  'credits.signup_valid_days': 'admin.identity.plans.entitlementCreditsSignupValidDays',
  'credits.period_days': 'admin.identity.plans.entitlementCreditsPeriodDays',
  'credits.token_rate': 'admin.identity.plans.entitlementCreditsTokenRate',
}

const MODEL_TIER_LABEL_KEYS: Record<string, MessageKey> = {
  basic: 'admin.identity.plans.modelsTierBasic',
  standard: 'admin.identity.plans.modelsTierStandard',
  advanced: 'admin.identity.plans.modelsTierAdvanced',
  premium: 'admin.identity.plans.modelsTierPremium',
}

function builtinPlanSlug(value: string): string | null {
  return BUILTIN_PLAN_SLUGS[value.trim().toLowerCase()] ?? null
}

/**
 * 内置计划名称的 i18n 键（按计划名称匹配）
 *
 * Args:
 *   value: 计划名称（Free/Pro/Max/Ultra/Signup Gift）
 *
 * Returns:
 *   文案键；非内置计划返回 null
 */
export function planNameKey(value: string): MessageKey | null {
  const slug = builtinPlanSlug(value)
  return slug ? (`admin.identity.plans.builtin.${slug}.name` as MessageKey) : null
}

/**
 * 内置计划描述的 i18n 键（按计划名称匹配）
 *
 * Args:
 *   value: 计划名称（Free/Pro/Max/Ultra/Signup Gift）
 *
 * Returns:
 *   文案键；非内置计划返回 null
 */
export function planDescriptionKey(value: string): MessageKey | null {
  const slug = builtinPlanSlug(value)
  return slug ? (`admin.identity.plans.builtin.${slug}.description` as MessageKey) : null
}

/**
 * 权益键的本地化标签键
 *
 * Args:
 *   entitlementKey: 权益键
 *
 * Returns:
 *   文案键；未知权益返回 null（调用方回退显示原 key）
 */
export function entitlementLabelKey(entitlementKey: string): MessageKey | null {
  return ENTITLEMENT_LABEL_KEYS[entitlementKey] ?? null
}

/**
 * 模型档位取值的本地化标签键
 *
 * Args:
 *   tier: 档位值
 *
 * Returns:
 *   文案键；未知档位返回 null
 */
export function modelTierLabelKey(tier: string): MessageKey | null {
  return MODEL_TIER_LABEL_KEYS[tier] ?? null
}
