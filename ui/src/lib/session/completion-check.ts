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
 * U3 完成核对（warn）：从事件流派生"是否还有未完成项"
 *
 * 纪律：
 * - 只做汇总呈现，不重算判据、不改完成度文本启发；
 * - 只提示不阻断：任务状态仍由后端决定；
 * - 只认最近一条核对事件，且其后一旦出现新的用户消息即视为过期（新一轮开始）。
 */

import type { SSEEventData } from "@/lib/api/types"

export type CompletionCheckBlocker = {
  kind: string
  text: string
  /** 可跳转目标：plan / files / timeline（缺省=仅提示） */
  jump?: string
}

export type CompletionCheck = {
  blockers: CompletionCheckBlocker[]
  mode: string
}

const ALLOWED_JUMPS = new Set(["plan", "files", "timeline"])

function parseBlockers(raw: unknown): CompletionCheckBlocker[] {
  if (!Array.isArray(raw)) return []
  const blockers: CompletionCheckBlocker[] = []
  for (const item of raw) {
    if (!item || typeof item !== "object") continue
    const record = item as Record<string, unknown>
    const text = typeof record.text === "string" ? record.text.trim() : ""
    if (!text) continue
    const kind = typeof record.kind === "string" ? record.kind : "other"
    const jump = typeof record.jump === "string" && ALLOWED_JUMPS.has(record.jump) ? record.jump : undefined
    blockers.push({ kind, text, jump })
  }
  return blockers
}

/**
 * 取最近一次有效的完成核对结果；无事件、条目为空或已被新一轮覆盖时返回 null
 */
export function latestCompletionCheck(events: SSEEventData[]): CompletionCheck | null {
  let lastIndex = -1
  for (let i = events.length - 1; i >= 0; i--) {
    if (events[i].type === "completion_check") {
      lastIndex = i
      break
    }
  }
  if (lastIndex < 0) return null

  // 其后出现用户消息 = 已开始新一轮，上一轮的核对条不再展示
  for (let i = lastIndex + 1; i < events.length; i++) {
    const ev = events[i]
    if (ev.type === "message" && (ev.data as { role?: string }).role === "user") return null
  }

  const data = events[lastIndex].data as { blockers?: unknown; mode?: unknown }
  const blockers = parseBlockers(data.blockers)
  if (blockers.length === 0) return null
  return { blockers, mode: typeof data.mode === "string" ? data.mode : "warn" }
}
