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

import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"
import { resolveClientLocale } from "@/i18n/client"
import { translate } from "@/i18n/translate"
import type { MessageKey } from "@/i18n/types"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/**
 * 等待任务完成, 并保证整体至少耗时 minMs。
 *
 * 用于手动刷新等轻量请求: 接口返回过快时加载动效一闪而过,
 * 用户会误以为按钮没有响应。仅对手动触发的刷新使用, 避免拖慢后台静默刷新。
 */
export async function withMinDuration<T>(task: Promise<T>, minMs = 500): Promise<T> {
  const startedAt = Date.now()
  try {
    return await task
  } finally {
    const remaining = minMs - (Date.now() - startedAt)
    if (remaining > 0) {
      await new Promise<void>((resolve) => setTimeout(resolve, remaining))
    }
  }
}

/** 星期标签键(索引与 Date.getDay() 对齐: 0=周日) */
const WEEK_DAY_KEYS: readonly MessageKey[] = [
  'common.weekday.sun',
  'common.weekday.mon',
  'common.weekday.tue',
  'common.weekday.wed',
  'common.weekday.thu',
  'common.weekday.fri',
  'common.weekday.sat',
]

/**
 * 将日期字符串格式化为相对日期标签(按当前界面语言输出)
 * - 今天 → "今天" / "Today"
 * - 昨天 → "昨天" / "Yesterday"
 * - 本周内 → "周一"..."周六" / "Mon"..."Sat"
 * - 更早 → "MM/DD"
 */
export function formatRelativeDate(dateStr: string | null | undefined): string {
  const locale = resolveClientLocale()
  const todayLabel = translate(locale, 'common.today')
  if (!dateStr) return todayLabel
  const date = new Date(dateStr)
  if (isNaN(date.getTime())) return todayLabel
  const now = new Date()

  // 归一化到当天 0:00
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const target = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  const diffDays = Math.floor((today.getTime() - target.getTime()) / (1000 * 60 * 60 * 24))

  if (diffDays === 0) return todayLabel
  if (diffDays === 1) return translate(locale, 'common.yesterday')

  // 仅"本周内"(周一起算)显示星期; 上周及更早一律显示日期。
  // 原实现按 diffDays < 7 判断, 上周四(距今6天)也会显示"周四", 与本周四无法区分。
  const weekdayIndex = (today.getDay() + 6) % 7  // 周一=0 ... 周日=6
  const weekStart = new Date(today.getFullYear(), today.getMonth(), today.getDate() - weekdayIndex)
  if (target >= weekStart) return translate(locale, WEEK_DAY_KEYS[date.getDay()])

  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${month}/${day}`
}

/**
 * 格式化文件大小
 * @param bytes 文件大小（字节）
 * @returns 格式化后的文件大小字符串，如 "2.52 MB"
 */
export function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  
  return `${(bytes / Math.pow(k, i)).toFixed(2)} ${sizes[i]}`
}
