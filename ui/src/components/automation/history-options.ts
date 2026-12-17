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

import {CheckCircle2, XCircle, Clock} from 'lucide-react'
import type {MessageKey} from '@/i18n/types'
import type {TaskExecutionStatus} from '@/lib/api/types'

export const STATUS_CONFIG: Record<
  TaskExecutionStatus,
  {icon: typeof CheckCircle2; color: string; key: MessageKey}
> = {
  success: {icon: CheckCircle2, color: 'text-success-500 dark:text-success-400', key: 'automation.status.success'},
  failed: {icon: XCircle, color: 'text-destructive', key: 'automation.status.failed'},
  waiting: {icon: Clock, color: 'text-warning-600 dark:text-warning-400', key: 'automation.status.waiting'},
  running: {icon: Clock, color: 'text-info-500 dark:text-info-400', key: 'automation.status.running'},
}

/** 状态筛选选项 */
export const STATUS_FILTERS: {value: string; key: MessageKey}[] = [
  {value: '', key: 'automation.filter.statusAll'},
  {value: 'success', key: 'automation.status.success'},
  {value: 'failed', key: 'automation.status.failed'},
  {value: 'running', key: 'automation.status.running'},
  {value: 'waiting', key: 'automation.status.waiting'},
]

/** 触发方式筛选选项 */
export const TRIGGER_FILTERS: {value: string; key: MessageKey}[] = [
  {value: '', key: 'automation.filter.all'},
  {value: 'manual', key: 'automation.trigger.manual'},
  {value: 'automatic', key: 'automation.trigger.auto'},
]
