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
 * 对话发送队列的阶段推进规则
 *
 * 前端本地队列按"当前轮结束后再发下一条"串行执行, 需要区分三种阶段:
 * - idle: 未派发, 队列非空且会话空闲时可派发下一条
 * - awaiting-start: 已派发但尚未观察到新一轮开始(发送请求刚发出, 状态更新有延迟)
 * - running: 新一轮已在执行, 需等它结束
 */
export type SendQueuePhase = 'idle' | 'awaiting-start' | 'running'

/**
 * 根据会话繁忙状态推进队列阶段
 *
 * Args:
 *   phase: 当前阶段
 *   busy: 会话是否繁忙(running/pending 或仍在流式输出)
 *
 * Returns:
 *   下一个阶段; `awaiting-start` 在未观测到繁忙时保持不变, 由调用方用超时兜底
 */
export function nextSendQueuePhase({
  phase,
  busy,
}: {
  phase: SendQueuePhase
  busy: boolean
}): SendQueuePhase {
  if (phase === 'awaiting-start') return busy ? 'running' : 'awaiting-start'
  if (phase === 'running') return busy ? 'running' : 'idle'
  return 'idle'
}

/**
 * 把队列中的一条移到新位置(拖拽排序)
 *
 * Args:
 *   items: 当前队列
 *   from: 起始下标
 *   to: 目标下标
 *
 * Returns:
 *   新数组; 下标非法或位置未变时原样返回,避免无意义重渲染
 */
export function moveQueueItem<T>(items: T[], from: number, to: number): T[] {
  if (from === to) return items
  if (from < 0 || to < 0 || from >= items.length || to >= items.length) return items
  const next = items.slice()
  const [moved] = next.splice(from, 1)
  next.splice(to, 0, moved)
  return next
}
