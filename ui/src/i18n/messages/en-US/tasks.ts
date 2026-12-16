// Copyright 2026 ThxBro Contributors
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
 * 任务总览(账本)文案
 */
export const tasks = {
  'tasks.origin.backToSource': 'Back to source task',
  'tasks.workers.waiting': '{count} waiting for you',
  'tasks.workers.running': '{count} running',
  'tasks.workers.allDone': 'All finished',
  'tasks.workers.summary': 'Subtasks {completed}/{total} finished · {headline}',
  'tasks.workers.hidden': '{count} more subtasks not shown',
  'tasks.item.newMessages': '{count} new messages',
  'tasks.item.waitReason': 'Waiting reason: {reason}',
  'tasks.item.failureSummary': 'Failure summary: {summary}',
  'tasks.item.artifacts': '{count} artifacts',
  'tasks.loadFailed': 'Failed to load the task overview',
  'tasks.page.title': 'Task overview',
  'tasks.page.description':
    'Tasks in progress, recently completed work and deliverables across sessions; click any item to return to its session.',
  'tasks.actions.refresh': 'Refresh',
  'tasks.loading': 'Loading...',
  'tasks.disabled': 'Task overview is disabled (TASK_LEDGER_ENABLED=off)',
  'tasks.empty': 'No data yet',
  'tasks.summary.active': 'Unfinished tasks',
  'tasks.summary.waiting': 'Waiting for you',
  'tasks.summary.recent': 'Recently completed',
  'tasks.summary.artifacts': 'Deliverables',
  'tasks.section.active': 'In progress',
  'tasks.section.recent': 'Recently completed',
  'tasks.section.artifacts': 'Deliverables',
  'tasks.empty.active': 'No tasks are running right now',
  'tasks.empty.recent': 'No completed tasks yet',
  'tasks.empty.artifacts': 'No deliverables yet',
} as const
