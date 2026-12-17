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
 * 深度研究展示工具函数 - 纯函数，便于单元测试与复用
 *
 * 与后端 ResearchSummary/ResearchInsight 模型对齐，提供：
 * - 安全提取研究总结与洞察数组（异常数据兜底）
 * - 相关性评分格式化与分档颜色样式
 */
import type { ToolEvent, ResearchSummary, ResearchInsight } from '@/lib/api/types'
import { getToolContent } from './utils'

/** 从工具事件中安全提取 ResearchSummary，异常数据返回 null */
export function extractResearchSummary(tool: ToolEvent): ResearchSummary | null {
  const content = getToolContent(tool)
  const summary = content?.summary
  if (!summary || typeof summary !== 'object') return null
  const s = summary as ResearchSummary
  if (typeof s.query !== 'string') return null
  return s
}

/** 安全提取洞察数组，非数组或异常数据返回空数组 */
export function extractInsights(value: unknown): ResearchInsight[] {
  if (!Array.isArray(value)) return []
  return value.filter(
    (item): item is ResearchInsight =>
      item != null && typeof item === 'object' && typeof (item as ResearchInsight).content === 'string'
  )
}

/** 将相关性评分格式化为百分比展示，异常评分显示为 "-" */
export function formatScore(score: unknown): string {
  if (score == null) return '-'
  const n = typeof score === 'number' ? score : Number(score)
  if (!Number.isFinite(n)) return '-'
  return `${Math.round(n * 100)}%`
}

/** 评分对应的颜色样式（核心/补充/参考三档） */
export function scoreBadgeClass(score: number): string {
  if (score >= 0.8) return 'bg-success-50 dark:bg-success-950/40 text-success-700 dark:text-success-300 border-success-200 dark:border-success-800'
  if (score >= 0.5) return 'bg-warning-50 dark:bg-warning-950/40 text-warning-700 dark:text-warning-300 border-warning-200 dark:border-warning-800'
  return 'bg-muted text-muted-foreground border-border'
}

/** 安全提取非空字符串数组，用于 follow_up_queries 等列表字段 */
export function extractStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is string => typeof item === 'string' && item.trim() !== '')
}
