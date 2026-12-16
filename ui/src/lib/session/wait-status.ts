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
 * U2 等待原因可见化：把既有事件流派生为"阶段 · 正在做什么 · 已等待多久"
 *
 * 目的：让用户能区分"正常慢"与"卡住了"。
 * 纪律：
 * - 纯函数，只读既有事件字段（不新增请求、不轮询）；
 * - 只统计最后一轮（最后一条用户消息之后），历史轮次的步骤/工具不算当前进度；
 * - 开关关闭时不调用本模块，思考指示器保持现状。
 */

import type { ChatMessage, PlanStep, SSEEventData, StepEvent, ToolEvent } from "@/lib/api/types"
import { eventTsToMs } from "@/lib/session/session-events"
import { getFriendlyToolLabel } from "@/components/chat/tool-use/utils"
import { resolveClientLocale } from "@/i18n/client"
import { translate } from "@/i18n/translate"

/** 最近事件静默多久算"可能卡住"（秒） */
export const WAIT_STALL_SECONDS = 60

export type WaitPhase = "preparing" | "planning" | "executing" | "waiting_input" | "idle"

export type WaitStatus = {
  phase: WaitPhase
  /** 阶段文案：准备中 / 规划中 / 执行中 / 等待中 / 已完成 */
  phaseLabel: string
  /** 正在做什么（一句话） */
  action: string
  /** 在等谁/等什么（等待用户或后台任务时非空） */
  waitingOn: string | null
  /** 本轮起点（毫秒），未知为 null */
  startedAtMs: number | null
  /** 已等待秒数 */
  elapsedSec: number
  /** 距最近一条事件过去多少秒 */
  silentSec: number
  /** 最近事件静默超过阈值（仅执行/规划阶段，等待人类输入时不提示） */
  stalled: boolean
}

function isUserMessage(ev: SSEEventData): boolean {
  return ev.type === "message" && (ev.data as ChatMessage).role === "user"
}

function eventCreatedAtMs(ev: SSEEventData): number | null {
  const data = ev.data as { created_at?: unknown } | undefined
  return eventTsToMs(data?.created_at)
}

/** 后台任务句柄（{task_id, tool_name}），非法项丢弃 */
function parseAsyncHandles(raw: unknown): Array<{ task_id?: string; tool_name?: string }> {
  if (!Array.isArray(raw)) return []
  const handles: Array<{ task_id?: string; tool_name?: string }> = []
  for (const item of raw) {
    if (!item || typeof item !== "object") continue
    const record = item as Record<string, unknown>
    const taskId = typeof record.task_id === "string" ? record.task_id.trim() : ""
    const toolName = typeof record.tool_name === "string" ? record.tool_name.trim() : ""
    if (!taskId && !toolName) continue
    handles.push({ task_id: taskId || undefined, tool_name: toolName || undefined })
  }
  return handles
}

function truncate(text: string, max: number): string {
  const value = text.trim()
  return value.length > max ? `${value.slice(0, max)}…` : value
}

/**
 * 开关包装：关闭时返回 null（调用方渲染原思考指示器，行为与改动前一致）
 *
 * 单独抽出以便对"关闭态"做断言，避免只能靠整页渲染测试验证。
 */
export function resolveWaitStatus({
  enabled,
  events,
  sessionStatus,
  nowMs,
}: {
  enabled: boolean
  events: SSEEventData[]
  sessionStatus?: string | null
  nowMs: number
}): WaitStatus | null {
  if (!enabled) return null
  return deriveWaitStatus({ events, sessionStatus, nowMs })
}

/**
 * 从事件流 + 会话状态派生等待状态
 *
 * @param events 会话事件（含乐观回显的用户消息）
 * @param sessionStatus 会话状态（running/waiting/pending/completed）
 * @param nowMs 当前时间（由调用方的秒级节拍注入，便于纯函数与测试）
 */
export function deriveWaitStatus({
  events,
  sessionStatus,
  nowMs = Date.now(),
}: {
  events: SSEEventData[]
  sessionStatus?: string | null
  nowMs?: number
}): WaitStatus {
  // 只统计最后一轮：历史轮次的 completed 步骤不代表当前进度
  let roundStart = 0
  for (let i = events.length - 1; i >= 0; i--) {
    if (isUserMessage(events[i])) {
      roundStart = i
      break
    }
  }
  const round = events.slice(roundStart)

  let startedAtMs: number | null = null
  let lastEventMs: number | null = null
  let latestPlan: PlanStep[] | null = null
  let latestStep: StepEvent | null = null
  let latestTool: ToolEvent | null = null
  let asyncHandles: Array<{ task_id?: string; tool_name?: string }> = []
  let hasWait = false
  let askText = ""
  let finished = false

  for (const ev of round) {
    const ts = eventCreatedAtMs(ev)
    if (ts !== null) {
      if (startedAtMs === null) startedAtMs = ts
      lastEventMs = ts
    }
    switch (ev.type) {
      case "plan": {
        const steps = (ev.data as { steps?: unknown }).steps
        if (Array.isArray(steps)) latestPlan = steps as PlanStep[]
        // 唤醒续接后(等待事件之后又有新进展)不再算等待中
        hasWait = false
        asyncHandles = []
        // 有新的执行进展即撤销"已完成"(最终答案之后仍可能继续推进)
        finished = false
        break
      }
      case "step":
        latestStep = ev.data as StepEvent
        hasWait = false
        asyncHandles = []
        finished = false
        break
      case "tool":
        latestTool = ev.data as ToolEvent
        hasWait = false
        asyncHandles = []
        finished = false
        break
      case "wait":
        hasWait = true
        finished = false
        asyncHandles = parseAsyncHandles((ev.data as { async_handles?: unknown }).async_handles)
        break
      case "message": {
        const msg = ev.data as ChatMessage
        // 仅"非思考"的最终答案代表本轮收口: 规划/执行阶段会产出
        // is_thinking=true 且 is_final=true 的思考聚合消息(见 group-collaboration
        // 的同款判据),若把它当收口会让状态条在任务仍在跑时提前显示"已完成"。
        if (msg.role === "assistant" && msg.is_final && !msg.is_thinking) finished = true
        if (msg.role === "assistant" && msg.is_ask && (msg.message || "").trim()) {
          askText = msg.message.trim()
        }
        // 非心跳的正文到达 = 已从等待中恢复(心跳"异步任务仍在执行"不算恢复)
        if (msg.role === "assistant" && !msg.is_heartbeat && !msg.is_streaming) {
          hasWait = false
          asyncHandles = []
        }
        break
      }
      default:
        break
    }
  }

  const elapsedSec = startedAtMs !== null ? Math.max(0, Math.floor((nowMs - startedAtMs) / 1000)) : 0
  const silentSec = lastEventMs !== null ? Math.max(0, Math.floor((nowMs - lastEventMs) / 1000)) : 0

  let phase: WaitPhase
  if (finished) phase = "idle"
  else if (hasWait) phase = "waiting_input"
  else if (sessionStatus === "pending") phase = "preparing"
  else if (!latestPlan && !latestStep && !latestTool) phase = "planning"
  else phase = "executing"

  const locale = resolveClientLocale()
  const phaseLabels: Record<WaitPhase, string> = {
    preparing: translate(locale, "lib.wait.phase.preparing"),
    planning: translate(locale, "lib.wait.phase.planning"),
    executing: translate(locale, "lib.wait.phase.executing"),
    waiting_input: translate(locale, "lib.wait.phase.waitingInput"),
    idle: translate(locale, "lib.wait.phase.idle"),
  }

  let action: string
  let waitingOn: string | null = null

  switch (phase) {
    case "preparing":
      action = translate(locale, "lib.wait.action.preparing")
      break
    case "planning":
      action = translate(locale, "lib.wait.action.planning")
      break
    case "idle":
      action = translate(locale, "lib.wait.action.idle")
      break
    case "waiting_input":
      if (asyncHandles.length > 0) {
        const names = asyncHandles
          .map((h) => h.tool_name || h.task_id || "")
          .filter(Boolean)
        action = translate(locale, "lib.wait.action.waitingAsync", { count: asyncHandles.length })
        waitingOn = names.length > 0
          ? translate(locale, "lib.wait.waitingOn.asyncTasks", {
              names: names.join(translate(locale, "lib.wait.listSeparator")),
            })
          : translate(locale, "lib.wait.waitingOn.asyncTasksEmpty")
      } else if (askText) {
        action = translate(locale, "lib.wait.action.waitingAnswer")
        waitingOn = translate(locale, "lib.wait.waitingOn.answer", { text: truncate(askText, 60) })
      } else {
        action = translate(locale, "lib.wait.action.waitingConfirm")
        waitingOn = translate(locale, "lib.wait.waitingOn.reply")
      }
      break
    case "executing":
    default: {
      const runningStep = latestStep && latestStep.status === "running" ? latestStep : null
      if (runningStep && runningStep.description) {
        action = translate(locale, "lib.wait.action.executing", {
          description: truncate(runningStep.description, 40),
        })
      } else if (latestTool) {
        action = getFriendlyToolLabel(latestTool)
      } else {
        action = translate(locale, "lib.wait.action.preparingStep")
      }
      break
    }
  }

  return {
    phase,
    phaseLabel: phaseLabels[phase],
    action,
    waitingOn,
    startedAtMs,
    elapsedSec,
    silentSec,
    // 等待人类输入时"静默"是正常的，不做卡住提示
    stalled: phase !== "idle" && phase !== "waiting_input" && silentSec >= WAIT_STALL_SECONDS,
  }
}
