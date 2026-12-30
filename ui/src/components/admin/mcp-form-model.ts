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

import type { MessageKey } from '@/i18n/types'
import type {
  AdminMCPServer,
  CreateMCPServerParams,
  MCPTransport,
  McpToolInfo,
  UpdateMCPServerParams,
} from '@/lib/api/types'

/** MCP 新增/编辑表单字段 */
export type McpFormFields = Readonly<{
  serverName: string
  url: string
  transport: MCPTransport
  description: string
  category: 'system' | 'platform'
  platformName: string
  enabled: boolean
  cacheableTools: string[]
  idempotentTools: string[]
  invokeTimeout: string
  maxConcurrency: string
}>

/** 调用稳定性数值结果 */
export type McpStabilityValues = Readonly<{
  invokeTimeout: number | null
  maxConcurrency: number | null
}>

/** 调用稳定性校验结果 */
export type McpStabilityResult =
  | Readonly<{ ok: true; invokeTimeout: number | null; maxConcurrency: number | null }>
  | Readonly<{ ok: false; error: MessageKey }>

/** 服务名仅允许 ASCII 标识字符(拼入 LLM 工具名 mcp_{name}_{tool}) */
const SERVER_NAME_RE = /^[a-zA-Z0-9_-]+$/

/**
 * 按工具列表过滤白名单(仅保留MCP服务实际提供的工具)
 *
 * 多选模式选项与提交值均以此为约束: 不在服务工具列表中的配置值被移除。
 * tools为null(服务不可达,仅展示已配置项)时原样返回,避免探测失败清空已有配置。
 *
 * Args:
 *   whitelist: 当前白名单
 *   tools: 服务实际提供的工具列表, null 表示不可用
 *
 * Returns:
 *   过滤后的白名单
 */
export function filterWhitelistByTools(whitelist: string[], tools: McpToolInfo[] | null): string[] {
  if (tools === null) return whitelist
  const toolSet = new Set(tools.map((t) => t.name))
  return whitelist.filter((name) => toolSet.has(name))
}

/**
 * 由编辑目标生成表单初始字段
 *
 * Args:
 *   server: 待编辑服务; 新增时为 null
 *
 * Returns:
 *   与表单状态一一对应的初始字段
 */
export function createMcpFormFields(server: AdminMCPServer | null): McpFormFields {
  return {
    serverName: server?.server_name || '',
    url: server?.url || '',
    transport: server?.transport === 'sse' ? 'sse' : 'streamable_http',
    description: server?.description || '',
    category: server?.category || 'system',
    platformName: server?.platform_name || '',
    enabled: server?.enabled ?? true,
    cacheableTools: server?.cacheable_tools || [],
    idempotentTools: server?.idempotent_tools || [],
    invokeTimeout: server?.invoke_timeout != null ? String(server.invoke_timeout) : '',
    maxConcurrency: server?.max_concurrency != null ? String(server.max_concurrency) : '',
  }
}

/**
 * 校验 MCP 表单必填项
 *
 * 校验顺序即提交时的报错优先级: 服务名必填 → 服务名字符集 → URL → 平台名称
 *
 * Args:
 *   fields: 当前表单字段
 *
 * Returns:
 *   首个校验失败的 i18n 文案 key; 全部通过返回 null
 */
export function validateMcpBaseFields(
  fields: Pick<McpFormFields, 'serverName' | 'url' | 'category' | 'platformName'>,
): MessageKey | null {
  if (!fields.serverName.trim()) return 'admin.integrations.mcp.form.nameRequired'
  // 服务名拼入LLM工具名(mcp_{name}_{tool}),仅允许ASCII标识字符,
  // 中文等非法字符会被LLM API拒绝(Invalid function name)导致会话异常
  if (!SERVER_NAME_RE.test(fields.serverName.trim())) return 'admin.integrations.mcp.form.nameInvalid'
  if (!fields.url.trim()) return 'admin.integrations.mcp.form.urlRequired'
  if (fields.category === 'platform' && !fields.platformName.trim()) {
    return 'admin.integrations.mcp.form.platformNameRequired'
  }
  return null
}

/**
 * 解析可选的数值输入(空串归为 null)
 *
 * Args:
 *   raw: 用户输入的原始字符串
 *
 * Returns:
 *   空串返回 null, 否则返回 Number 转换结果
 */
function parseOptionalNumber(raw: string): number | null {
  return raw.trim() === '' ? null : Number(raw)
}

/**
 * 判断数值是否为空或落在闭区间内
 *
 * Args:
 *   value: 已解析的数值, null 表示使用平台默认
 *   min: 允许下限
 *   max: 允许上限
 *
 * Returns:
 *   合法(含 null)返回 true
 */
function isLimitInRange(value: number | null, min: number, max: number): boolean {
  return value === null || (Number.isInteger(value) && value >= min && value <= max)
}

/**
 * 校验调用稳定性字段(超时秒数与并发上限)
 *
 * 校验顺序: 超时 → 并发
 *
 * Args:
 *   invokeTimeout: 超时输入(空串=平台默认)
 *   maxConcurrency: 并发上限输入(空串=平台默认)
 *
 * Returns:
 *   解析后的数值, 或首个校验失败文案 key
 */
export function validateMcpStabilityFields(
  invokeTimeout: string,
  maxConcurrency: string,
): McpStabilityResult {
  const parsedTimeout = parseOptionalNumber(invokeTimeout)
  if (!isLimitInRange(parsedTimeout, 1, 3600)) {
    return { ok: false, error: 'admin.integrations.mcp.form.timeoutInvalid' }
  }
  const parsedConcurrency = parseOptionalNumber(maxConcurrency)
  if (!isLimitInRange(parsedConcurrency, 1, 64)) {
    return { ok: false, error: 'admin.integrations.mcp.form.concurrencyInvalid' }
  }
  return { ok: true, invokeTimeout: parsedTimeout, maxConcurrency: parsedConcurrency }
}

/**
 * 构造新增与更新共用的服务基础参数
 *
 * 多选模式下白名单按服务实际工具列表过滤; system 类别不提交平台名。
 *
 * Args:
 *   fields: 当前表单字段
 *   stability: 已通过校验的调用稳定性数值
 *   serverTools: 服务实际工具列表, null 表示不可用
 *
 * Returns:
 *   与后端契约对齐的基础参数
 */
function buildMcpBaseParams(
  fields: McpFormFields,
  stability: McpStabilityValues,
  serverTools: McpToolInfo[] | null,
): UpdateMCPServerParams {
  return {
    url: fields.url,
    transport: fields.transport,
    description: fields.description,
    category: fields.category,
    platform_name: fields.category === 'platform' ? fields.platformName : undefined,
    enabled: fields.enabled,
    cacheable_tools: filterWhitelistByTools(fields.cacheableTools, serverTools),
    idempotent_tools: filterWhitelistByTools(fields.idempotentTools, serverTools),
    invoke_timeout: stability.invokeTimeout,
    max_concurrency: stability.maxConcurrency,
  }
}

/**
 * 构造更新 MCP 服务请求参数
 *
 * Args:
 *   fields: 当前表单字段
 *   stability: 已通过校验的调用稳定性数值
 *   serverTools: 服务实际工具列表, null 表示不可用
 *
 * Returns:
 *   与后端契约对齐的更新载荷
 */
export function buildMcpUpdateParams(
  fields: McpFormFields,
  stability: McpStabilityValues,
  serverTools: McpToolInfo[] | null,
): UpdateMCPServerParams {
  return buildMcpBaseParams(fields, stability, serverTools)
}

/**
 * 构造新增 MCP 服务请求参数
 *
 * Args:
 *   fields: 当前表单字段
 *   stability: 已通过校验的调用稳定性数值
 *   serverTools: 服务实际工具列表, null 表示不可用
 *
 * Returns:
 *   与后端契约对齐的新增载荷
 */
export function buildMcpCreateParams(
  fields: McpFormFields,
  stability: McpStabilityValues,
  serverTools: McpToolInfo[] | null,
): CreateMCPServerParams {
  return {
    server_name: fields.serverName,
    ...buildMcpBaseParams(fields, stability, serverTools),
  }
}
