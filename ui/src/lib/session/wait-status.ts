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
import type { SupportedLocale } from "@/i18n/config"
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

/** 后台任务句柄（{task_id, tool_name}） */
type AsyncHandle = { task_id?: string; tool_name?: string }

/** 最后一轮事件的累计状态 */
type RoundState = {
  startedAtMs: number | null
  lastEventMs: number | null
  latestPlan: PlanStep[] | null
  latestStep: StepEvent | null
  latestTool: ToolEvent | null
  asyncHandles: AsyncHandle[]
  hasWait: boolean
  askText: string
  finished: boolean
}

type RoundEventHandler = (state: RoundState, ev: SSEEventData) => void

type ActionResolution = {
  action: string
  waitingOn: string | null
}

/** 后台任务句柄（{task_id, tool_name}），非法项丢弃 */
function parseAsyncHandles(raw: unknown): AsyncHandle[] {
  if (!Array.isArray(raw)) return []
  const handles: AsyncHandle[] = []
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
 * 定位最后一轮起点（最后一条用户消息的下标）
 *
 * Args:
 *   events: 会话事件
 *
 * Returns:
 *   最后一轮起点下标；无用户消息时为 0
 */
function findRoundStart(events: SSEEventData[]): number {
  for (let i = events.length - 1; i >= 0; i--) {
    if (isUserMessage(events[i])) return i
  }
  return 0
}

/** 新进展到达后撤销等待态、后台任务句柄与"已完成"标记 */
function resetWaitProgress(state: RoundState): void {
  state.hasWait = false
  state.asyncHandles = []
  state.finished = false
}

function handlePlanEvent(state: RoundState, ev: SSEEventData): void {
  const steps = (ev.data as { steps?: unknown }).steps
  if (Array.isArray(steps)) state.latestPlan = steps as PlanStep[]
  // 唤醒续接后(等待事件之后又有新进展)不再算等待中；最终答案之后仍可能继续推进
  resetWaitProgress(state)
}

function handleStepEvent(state: RoundState, ev: SSEEventData): void {
  state.latestStep = ev.data as StepEvent
  resetWaitProgress(state)
}

function handleToolEvent(state: RoundState, ev: SSEEventData): void {
  state.latestTool = ev.data as ToolEvent
  resetWaitProgress(state)
}

function handleWaitEvent(state: RoundState, ev: SSEEventData): void {
  state.hasWait = true
  state.finished = false
  state.asyncHandles = parseAsyncHandles((ev.data as { async_handles?: unknown }).async_handles)
}

function handleMessageEvent(state: RoundState, ev: SSEEventData): void {
  const msg = ev.data as ChatMessage
  // 仅"非思考"的最终答案代表本轮收口: 规划/执行阶段会产出
  // is_thinking=true 且 is_final=true 的思考聚合消息(见 group-collaboration
  // 的同款判据),若把它当收口会让状态条在任务仍在跑时提前显示"已完成"。
  if (msg.role === "assistant" && msg.is_final && !msg.is_thinking) state.finished = true
  if (msg.role === "assistant" && msg.is_ask && (msg.message || "").trim()) {
    state.askText = msg.message.trim()
  }
  // 非心跳、非流式的助手消息到达 = 已从等待中恢复(心跳"异步任务仍在执行"不算恢复)
  if (msg.role === "assistant" && !msg.is_heartbeat && !msg.is_streaming) {
    state.hasWait = false
    state.asyncHandles = []
  }
}

/** 按事件类型分派的状态处理器（未知事件仅计入时间戳） */
const ROUND_EVENT_HANDLERS = new Map<SSEEventData["type"], RoundEventHandler>([
  ["plan", handlePlanEvent],
  ["step", handleStepEvent],
  ["tool", handleToolEvent],
  ["wait", handleWaitEvent],
  ["message", handleMessageEvent],
])

/**
 * 将单条事件并入轮次累计状态
 *
 * Args:
 *   state: 轮次累计状态（就地更新）
 *   ev: 单条会话事件
 */
function applyRoundEvent(state: RoundState, ev: SSEEventData): void {
  const ts = eventCreatedAtMs(ev)
  if (ts !== null) {
    if (state.startedAtMs === null) state.startedAtMs = ts
    state.lastEventMs = ts
  }
  ROUND_EVENT_HANDLERS.get(ev.type)?.(state, ev)
}

/**
 * 汇总最后一轮事件的状态
 *
 * Args:
 *   round: 最后一轮事件（从最后一条用户消息开始）
 *
 * Returns:
 *   累计后的轮次状态
 */
function collectRoundState(round: SSEEventData[]): RoundState {
  const state: RoundState = {
    startedAtMs: null,
    lastEventMs: null,
    latestPlan: null,
    latestStep: null,
    latestTool: null,
    asyncHandles: [],
    hasWait: false,
    askText: "",
    finished: false,
  }
  for (const ev of round) applyRoundEvent(state, ev)
  return state
}

/**
 * 判定当前等待阶段
 *
 * Args:
 *   state: 轮次累计状态
 *   sessionStatus: 会话状态（running/waiting/pending/completed）
 *
 * Returns:
 *   阶段枚举，优先级为已完成 > 等待输入 > 准备 > 规划 > 执行
 */
function resolvePhase(state: RoundState, sessionStatus?: string | null): WaitPhase {
  if (state.finished) return "idle"
  if (state.hasWait) return "waiting_input"
  if (sessionStatus === "pending") return "preparing"
  if (!state.latestPlan && !state.latestStep && !state.latestTool) return "planning"
  return "executing"
}

/**
 * 生成各阶段文案表
 *
 * Args:
 *   locale: 当前界面语言
 *
 * Returns:
 *   按阶段枚举索引的文案表
 */
function buildPhaseLabels(locale: SupportedLocale): Record<WaitPhase, string> {
  return {
    preparing: translate(locale, "lib.wait.phase.preparing"),
    planning: translate(locale, "lib.wait.phase.planning"),
    executing: translate(locale, "lib.wait.phase.executing"),
    waiting_input: translate(locale, "lib.wait.phase.waitingInput"),
    idle: translate(locale, "lib.wait.phase.idle"),
  }
}

/**
 * 解析等待输入阶段的动作与等待对象
 *
 * Args:
 *   state: 轮次累计状态
 *   locale: 当前界面语言
 *
 * Returns:
 *   动作文案与等待对象
 */
function resolveWaitingAction(state: RoundState, locale: SupportedLocale): ActionResolution {
  if (state.asyncHandles.length > 0) {
    const names = state.asyncHandles
      .map((h) => h.tool_name || h.task_id || "")
      .filter(Boolean)
    return {
      action: translate(locale, "lib.wait.action.waitingAsync", { count: state.asyncHandles.length }),
      waitingOn: names.length > 0
        ? translate(locale, "lib.wait.waitingOn.asyncTasks", {
            names: names.join(translate(locale, "lib.wait.listSeparator")),
          })
        : translate(locale, "lib.wait.waitingOn.asyncTasksEmpty"),
    }
  }
  if (state.askText) {
    return {
      action: translate(locale, "lib.wait.action.waitingAnswer"),
      waitingOn: translate(locale, "lib.wait.waitingOn.answer", { text: truncate(state.askText, 60) }),
    }
  }
  return {
    action: translate(locale, "lib.wait.action.waitingConfirm"),
    waitingOn: translate(locale, "lib.wait.waitingOn.reply"),
  }
}

/**
 * 解析执行阶段的动作文案
 *
 * Args:
 *   state: 轮次累计状态
 *   locale: 当前界面语言
 *
 * Returns:
 *   动作文案（执行阶段无等待对象）
 */
function resolveExecutingAction(state: RoundState, locale: SupportedLocale): ActionResolution {
  const runningStep = state.latestStep && state.latestStep.status === "running" ? state.latestStep : null
  if (runningStep && runningStep.description) {
    return {
      action: translate(locale, "lib.wait.action.executing", {
        description: truncate(runningStep.description, 40),
      }),
      waitingOn: null,
    }
  }
  if (state.latestTool) {
    return { action: getFriendlyToolLabel(state.latestTool), waitingOn: null }
  }
  return { action: translate(locale, "lib.wait.action.preparingStep"), waitingOn: null }
}

/**
 * 按阶段分派动作解析
 *
 * Args:
 *   phase: 当前阶段
 *   state: 轮次累计状态
 *   locale: 当前界面语言
 *
 * Returns:
 *   动作文案与等待对象
 */
function resolvePhaseAction(phase: WaitPhase, state: RoundState, locale: SupportedLocale): ActionResolution {
  switch (phase) {
    case "preparing":
      return { action: translate(locale, "lib.wait.action.preparing"), waitingOn: null }
    case "planning":
      return { action: translate(locale, "lib.wait.action.planning"), waitingOn: null }
    case "idle":
      return { action: translate(locale, "lib.wait.action.idle"), waitingOn: null }
    case "waiting_input":
      return resolveWaitingAction(state, locale)
    case "executing":
    default:
      return resolveExecutingAction(state, locale)
  }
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
  const round = events.slice(findRoundStart(events))
  const state = collectRoundState(round)

  const elapsedSec = state.startedAtMs !== null ? Math.max(0, Math.floor((nowMs - state.startedAtMs) / 1000)) : 0
  const silentSec = state.lastEventMs !== null ? Math.max(0, Math.floor((nowMs - state.lastEventMs) / 1000)) : 0

  const phase = resolvePhase(state, sessionStatus)
  const locale = resolveClientLocale()
  const phaseLabels = buildPhaseLabels(locale)
  const { action, waitingOn } = resolvePhaseAction(phase, state, locale)

  return {
    phase,
    phaseLabel: phaseLabels[phase],
    action,
    waitingOn,
    startedAtMs: state.startedAtMs,
    elapsedSec,
    silentSec,
    // 等待人类输入时"静默"是正常的，不做卡住提示
    stalled: phase !== "idle" && phase !== "waiting_input" && silentSec >= WAIT_STALL_SECONDS,
  }
}
