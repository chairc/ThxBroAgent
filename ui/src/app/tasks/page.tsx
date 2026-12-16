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

import { TaskLedgerView } from '@/components/tasks/task-ledger-view'

/**
 * 任务总览页(助理层P0)
 *
 * 入口: 左侧边栏「任务总览」(TASK_LEDGER_ENABLED=on 时显示)。
 * 只读聚合进行中/最近完成/工作产物, 每条跳回原会话。
 */
export default function TasksPage() {
  return <TaskLedgerView />
}
