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

import {
  Bot,
  CalendarClock,
  FileText,
  GitFork,
  PenLine,
  Users,
  Workflow,
  type LucideIcon,
} from 'lucide-react'

import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'
import type { MessageKey } from '@/i18n/types'

/**
 * 任务/线索类型的统一展示配置(图标 + 字典键)
 *
 * 同一条线索可能出现在多个入口: 左栏会话列表、任务总览(账本)。
 * 两处必须用同一套标签, 否则用户会对"子任务/Bot 委派"产生两套心智。
 *
 * - scheduled/template: 合并任务条目的类型标记(左栏既有)
 * - manual/worker/bot/automation/fork: 账本线索来源(后端派生, 只读)
 */
export const TASK_TYPE_CONFIG: Record<string, { icon: LucideIcon; labelKey: MessageKey }> = {
  scheduled: { icon: CalendarClock, labelKey: 'lib.taskType.scheduled' },
  template: { icon: FileText, labelKey: 'lib.taskType.template' },
  manual: { icon: PenLine, labelKey: 'lib.taskType.manual' },
  worker: { icon: Users, labelKey: 'lib.taskType.worker' },
  bot: { icon: Bot, labelKey: 'lib.taskType.bot' },
  automation: { icon: Workflow, labelKey: 'lib.taskType.automation' },
  fork: { icon: GitFork, labelKey: 'lib.taskType.fork' },
}

/**
 * 读取任务/线索类型的展示标签(未知类型回退 scheduled)
 *
 * Args:
 *   type: 后端派生的任务类型
 *
 * Returns:
 *   本地化标签
 */
export function taskTypeLabel(type?: string | null): string {
  const config = TASK_TYPE_CONFIG[type || 'scheduled'] ?? TASK_TYPE_CONFIG.scheduled
  return translate(resolveClientLocale(), config.labelKey)
}
