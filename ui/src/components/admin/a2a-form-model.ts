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

import type { MessageKey, MessageParams } from '@/i18n/types'
import type {
  A2AAuthScheme,
  CreateA2AServerAdminParams,
  UpdateA2AServerParams,
} from '@/lib/api/types'

/** 翻译函数签名, 与 useI18n 返回的 t 一致 */
export type A2aTranslate = (key: MessageKey, params?: MessageParams) => string

/** A2A 新增/编辑表单字段 */
export type A2aFormFields = Readonly<{
  baseUrl: string
  category: 'system' | 'platform'
  platformName: string
  enabled: boolean
  authScheme: A2AAuthScheme
  authTokenHeader: string
  authToken: string
  apiKey: string
  staticHeaders: string
  authDirty: boolean
}>

/** 校验失败时用于 toast 的文案描述 */
export type A2aFormError = Readonly<{
  key: MessageKey
  params?: MessageParams
}>

/** 鉴权请求载荷: 策略与凭证分离, 凭证按策略落到 auth_config */
export type A2aAuthPayload = Readonly<{
  auth_scheme: A2AAuthScheme
  auth_token_header: string | undefined
  auth_config: Record<string, unknown>
}>

/** 鉴权载荷构造结果 */
export type A2aAuthPayloadResult =
  | Readonly<{ ok: true; payload: A2aAuthPayload }>
  | Readonly<{ ok: false; error: A2aFormError }>

/** 鉴权凭证构造结果 */
type AuthConfigResult =
  | Readonly<{ ok: true; authConfig: Record<string, unknown> }>
  | Readonly<{ ok: false; error: A2aFormError }>

/** 静态请求头解析结果 */
type StaticHeadersResult =
  | Readonly<{ ok: true; headers: Record<string, unknown> }>
  | Readonly<{ ok: false; error: A2aFormError }>

/**
 * 校验 A2A 表单必填项
 *
 * 校验顺序即提交时的报错优先级: Base URL → 平台名称
 *
 * Args:
 *   fields: 当前表单字段
 *
 * Returns:
 *   首个校验失败的 i18n 文案 key; 全部通过返回 null
 */
export function validateA2aBaseFields(fields: A2aFormFields): MessageKey | null {
  if (!fields.baseUrl.trim()) return 'admin.integrations.a2a.form.urlRequired'
  if (fields.category === 'platform' && !fields.platformName.trim()) {
    return 'admin.integrations.a2a.form.platformNameRequired'
  }
  return null
}

/**
 * 解析 static_headers 策略的 JSON 请求头
 *
 * Args:
 *   raw: 用户输入的多行 JSON 文本
 *   t: 翻译函数, 用于生成"必须为 JSON 对象"的错误消息
 *
 * Returns:
 *   解析后的请求头对象, 或可直接 toast 的文案描述
 */
function parseStaticHeaders(raw: string, t: A2aTranslate): StaticHeadersResult {
  try {
    const parsed: unknown = JSON.parse(raw || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error(t('admin.integrations.a2a.form.headersNotObject'))
    }
    if (Object.keys(parsed).length === 0) {
      return { ok: false, error: { key: 'admin.integrations.a2a.form.headersEmpty' } }
    }
    return { ok: true, headers: parsed as Record<string, unknown> }
  } catch (err) {
    if (!(err instanceof Error)) {
      return { ok: false, error: { key: 'admin.integrations.a2a.form.headersInvalidJsonBare' } }
    }
    return {
      ok: false,
      error: {
        key: 'admin.integrations.a2a.form.headersInvalidJson',
        params: { message: err.message },
      },
    }
  }
}

/**
 * 按出站鉴权策略校验凭证并构造 auth_config
 *
 * Args:
 *   fields: 当前表单字段
 *   t: 翻译函数
 *
 * Returns:
 *   与策略匹配的鉴权凭证对象, 或首个校验失败文案
 */
function buildA2aAuthConfig(fields: A2aFormFields, t: A2aTranslate): AuthConfigResult {
  if (fields.authScheme === 'bearer_token') {
    const token = fields.authToken.trim()
    if (!token) {
      return { ok: false, error: { key: 'admin.integrations.a2a.form.bearerTokenRequired' } }
    }
    return { ok: true, authConfig: { token } }
  }
  if (fields.authScheme === 'api_key') {
    const apiKey = fields.apiKey.trim()
    if (!apiKey) {
      return { ok: false, error: { key: 'admin.integrations.a2a.form.apiKeyRequired' } }
    }
    return { ok: true, authConfig: { api_key: apiKey } }
  }
  if (fields.authScheme === 'static_headers') {
    const parsed = parseStaticHeaders(fields.staticHeaders, t)
    if (!parsed.ok) return { ok: false, error: parsed.error }
    return { ok: true, authConfig: { headers: parsed.headers } }
  }
  return { ok: true, authConfig: {} }
}

/**
 * 构造鉴权请求载荷
 *
 * 编辑且未改动鉴权时不校验/不提交凭证, 避免空输入覆盖已存凭证
 *
 * Args:
 *   fields: 当前表单字段
 *   shouldSendAuth: 是否提交鉴权配置
 *   t: 翻译函数
 *
 * Returns:
 *   鉴权载荷构造结果
 */
export function buildA2aAuthPayload(
  fields: A2aFormFields,
  shouldSendAuth: boolean,
  t: A2aTranslate,
): A2aAuthPayloadResult {
  let authConfig: Record<string, unknown> = {}
  if (shouldSendAuth) {
    const result = buildA2aAuthConfig(fields, t)
    if (!result.ok) return result
    authConfig = result.authConfig
  }
  return {
    ok: true,
    payload: {
      auth_scheme: fields.authScheme,
      auth_token_header: fields.authTokenHeader.trim() || undefined,
      auth_config: authConfig,
    },
  }
}

/**
 * 构造新增与更新共用的服务基础字段
 *
 * Args:
 *   fields: 当前表单字段
 *
 * Returns:
 *   与后端契约对齐的基础参数
 */
function buildA2aBaseParams(fields: A2aFormFields): CreateA2AServerAdminParams {
  return {
    base_url: fields.baseUrl,
    category: fields.category,
    platform_name: fields.category === 'platform' ? fields.platformName : undefined,
    enabled: fields.enabled,
  }
}

/**
 * 构造更新 A2A 服务请求参数
 *
 * Args:
 *   fields: 当前表单字段
 *   authPayload: 已通过校验的鉴权载荷
 *   shouldSendAuth: 是否携带鉴权字段; 为 false 时省略, 后端保持原凭证
 *
 * Returns:
 *   与后端契约对齐的更新载荷
 */
export function buildA2aUpdateParams(
  fields: A2aFormFields,
  authPayload: A2aAuthPayload,
  shouldSendAuth: boolean,
): UpdateA2AServerParams {
  const baseParams = buildA2aBaseParams(fields)
  if (!shouldSendAuth) return baseParams
  return { ...baseParams, ...authPayload }
}

/**
 * 构造新增 A2A 服务请求参数
 *
 * Args:
 *   fields: 当前表单字段
 *   authPayload: 已通过校验的鉴权载荷
 *
 * Returns:
 *   与后端契约对齐的新增载荷
 */
export function buildA2aCreateParams(
  fields: A2aFormFields,
  authPayload: A2aAuthPayload,
): CreateA2AServerAdminParams {
  return { ...buildA2aBaseParams(fields), ...authPayload }
}
