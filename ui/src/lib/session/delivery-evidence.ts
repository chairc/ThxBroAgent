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
 * 交付凭据（助理层P0）：从既有事件流派生"这一轮到底交付了什么"
 *
 * 纪律：
 * - 只做汇总呈现，不改变后端完成判定、不重算完成度文本；
 * - 只统计当前轮次（最近一条用户消息之后），历史轮次不串味；
 * - 计划取最近一次 plan 事件，工具/文件按 id 去重，避免流式事件重复计数；
 * - 没有计划、没有工具、没有文件时返回 null，不渲染空卡片。
 */

import type { PlanStep, SSEEventData } from "@/lib/api/types"
import type { SupportedLocale } from "@/i18n/config"
import { resolveClientLocale } from "@/i18n/client"
import { translate } from "@/i18n/translate"

/** 单类证据最多保留的条目数：超出只保留计数，避免长会话展开时渲染抖动 */
export const DELIVERY_ITEMS_LIMIT = 20

export type DeliveryItemKind = "step" | "tool" | "file" | "blocker"

export type DeliveryEvidenceItem = {
  kind: DeliveryItemKind
  /** 步骤ID / 工具调用ID / 文件ID / 未收口序号：点击时据此回到时间线 */
  id: string
  /** 一句话文案：步骤描述 / 工具名 / 文件名 / 未收口说明 */
  label: string
  /** 需要关注：未完成步骤 / 失败工具 / 未就绪文件 / 未收口项 */
  attention: boolean
}

export type DeliveryEvidence = {
  /** 计划步骤：总数与已完成数 */
  steps: { total: number; completed: number }
  /** 工具调用：去重总数与失败数 */
  tools: { total: number; failed: number }
  /** 交付文件：最终文件数、已就绪数、同步中数 */
  files: { total: number; synced: number; pending: number }
  /** 完成核对未收口项数量（无核对事件为 0） */
  blockers: number
  /** 证据指针：按步骤/工具/文件/未收口的顺序，每类最多 DELIVERY_ITEMS_LIMIT 条 */
  items: DeliveryEvidenceItem[]
}

type ToolRecord = { id: string; failed: boolean; label: string }
type FileRecord = { id: string; final: boolean; status: string; label: string }

/** 取当前轮次起点：最近一条用户消息的下标 + 1 */
function currentRoundEvents(events: SSEEventData[]): SSEEventData[] {
  for (let i = events.length - 1; i >= 0; i--) {
    const event = events[i]
    if (event.type === "message" && (event.data as { role?: string }).role === "user") {
      return events.slice(i + 1)
    }
  }
  return events
}

function collectPlanSteps(events: SSEEventData[]): PlanStep[] {
  for (let i = events.length - 1; i >= 0; i--) {
    const event = events[i]
    if (event.type === "plan" && Array.isArray(event.data.steps)) {
      return event.data.steps
    }
  }
  return []
}

function collectTools(events: SSEEventData[]): Map<string, ToolRecord> {
  const tools = new Map<string, ToolRecord>()
  for (const event of events) {
    if (event.type !== "tool" || event.data.is_streaming) continue
    const tool = event.data as { tool_call_id?: unknown; name?: string; function?: string; success?: boolean | null }
    const id = typeof tool.tool_call_id === "string" && tool.tool_call_id
      ? tool.tool_call_id
      : `${tool.name ?? ""}:${tool.function ?? ""}`
    const previous = tools.get(id)
    const name = typeof tool.name === "string" ? tool.name : ""
    const fn = typeof tool.function === "string" ? tool.function : ""
    tools.set(id, {
      id,
      failed: previous?.failed === true || tool.success === false,
      label: [name, fn].filter(Boolean).join(".") || id,
    })
  }
  return tools
}

function collectFiles(events: SSEEventData[]): Map<string, FileRecord> {
  const files = new Map<string, FileRecord>()
  for (const event of events) {
    if (event.type !== "file") continue
    const payload = event.data as { file?: { id?: unknown; is_final?: unknown }; status?: unknown }
    const file = payload.file
    if (!file || typeof file.id !== "string" || !file.id) continue
    const filename = typeof (file as { filename?: unknown }).filename === "string"
      ? (file as { filename: string }).filename
      : file.id
    files.set(file.id, {
      id: file.id,
      final: file.is_final !== false,
      status: typeof payload.status === "string" ? payload.status : "synced",
      label: filename,
    })
  }
  return files
}

/** 最近一次完成核对的未收口项（文案 + 需要关注标记） */
function collectBlockers(events: SSEEventData[]): { id: string; label: string }[] {
  for (let i = events.length - 1; i >= 0; i--) {
    const event = events[i]
    if (event.type !== "completion_check") continue
    const blockers = (event.data as { blockers?: unknown }).blockers
    if (!Array.isArray(blockers)) return []
    return blockers
      .map((item, index) => {
        if (!item || typeof item !== "object") return null
        const text = (item as { text?: unknown }).text
        const label = typeof text === "string" ? text.trim() : ""
        return label ? { id: `blocker-${index}`, label } : null
      })
      .filter((item): item is { id: string; label: string } => item !== null)
  }
  return []
}

/** 按类收集证据指针，每类截断到 DELIVERY_ITEMS_LIMIT */
function buildItems(
  steps: PlanStep[],
  tools: Map<string, ToolRecord>,
  files: FileRecord[],
  blockers: { id: string; label: string }[],
  locale: SupportedLocale,
): DeliveryEvidenceItem[] {
  const stepItems: DeliveryEvidenceItem[] = steps.slice(0, DELIVERY_ITEMS_LIMIT).map((step, index) => ({
    kind: "step",
    id: typeof step.id === "string" && step.id ? step.id : `step-${index}`,
    label: typeof step.description === "string" && step.description
      ? step.description
      : translate(locale, "lib.delivery.stepFallback", { index: index + 1 }),
    attention: step.status !== "completed",
  }))
  const toolItems: DeliveryEvidenceItem[] = Array.from(tools.values())
    .slice(0, DELIVERY_ITEMS_LIMIT)
    .map((tool) => ({ kind: "tool", id: tool.id, label: tool.label, attention: tool.failed }))
  const fileItems: DeliveryEvidenceItem[] = files.slice(0, DELIVERY_ITEMS_LIMIT).map((file) => ({
    kind: "file",
    id: file.id,
    label: file.label,
    attention: file.status !== "synced",
  }))
  const blockerItems: DeliveryEvidenceItem[] = blockers.slice(0, DELIVERY_ITEMS_LIMIT).map((blocker) => ({
    kind: "blocker",
    id: blocker.id,
    label: blocker.label,
    attention: true,
  }))
  return [...stepItems, ...toolItems, ...fileItems, ...blockerItems]
}

/**
 * 派生交付凭据；当前轮次无任何可核对事实时返回 null
 */
export function deriveDeliveryEvidence(events: SSEEventData[]): DeliveryEvidence | null {
  const round = currentRoundEvents(events)
  const steps = collectPlanSteps(round)
  const tools = collectTools(round)
  const files = collectFiles(round)
  const blockers = collectBlockers(round)

  if (steps.length === 0 && tools.size === 0 && files.size === 0) return null

  const finalFiles = Array.from(files.values()).filter((file) => file.final && file.status !== "lost")
  return {
    steps: {
      total: steps.length,
      completed: steps.filter((step) => step.status === "completed").length,
    },
    tools: {
      total: tools.size,
      failed: Array.from(tools.values()).filter((tool) => tool.failed).length,
    },
    files: {
      total: finalFiles.length,
      synced: finalFiles.filter((file) => file.status === "synced").length,
      pending: finalFiles.filter((file) => file.status !== "synced" && file.status !== "lost").length,
    },
    blockers: blockers.length,
    items: buildItems(steps, tools, finalFiles, blockers, resolveClientLocale()),
  }
}

/**
 * 生成摘要文案（组件与测试共用，避免两处拼接不一致）
 */
export function summarizeDeliveryEvidence(evidence: DeliveryEvidence): string {
  const locale = resolveClientLocale()
  const parts: string[] = []
  if (evidence.steps.total > 0) {
    parts.push(translate(locale, "lib.delivery.summary.steps", {
      completed: evidence.steps.completed,
      total: evidence.steps.total,
    }))
  }
  if (evidence.files.total > 0) {
    parts.push(translate(locale, "lib.delivery.summary.files", { count: evidence.files.total }))
  }
  if (evidence.tools.failed > 0) {
    parts.push(translate(locale, "lib.delivery.summary.toolFailures", { count: evidence.tools.failed }))
  }
  if (evidence.blockers > 0) {
    parts.push(translate(locale, "lib.delivery.summary.blockers", { count: evidence.blockers }))
  }
  return parts.join(" · ")
}
