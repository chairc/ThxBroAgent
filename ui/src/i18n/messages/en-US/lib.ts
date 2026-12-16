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
 * 纯逻辑层标签表文案(会话状态/任务类型/等待状态/同步状态/协作与交付摘要/Bot 配置校验/请求钩子提示)
 */
export const libMessages = {
  'lib.wait.phase.preparing': 'Preparing',
  'lib.wait.phase.planning': 'Planning',
  'lib.wait.phase.executing': 'Executing',
  'lib.wait.phase.waitingInput': 'Waiting',
  'lib.wait.phase.idle': 'Done',
  'lib.wait.action.preparing': 'Preparing the runtime environment',
  'lib.wait.action.planning': 'Breaking down the task',
  'lib.wait.action.idle': 'This round is complete',
  'lib.wait.action.waitingAsync': 'Waiting for {count} background tasks to return',
  'lib.wait.action.waitingAnswer': 'Waiting for your answer',
  'lib.wait.action.waitingConfirm': 'Waiting for your confirmation or more information',
  'lib.wait.action.executing': 'Running: {description}',
  'lib.wait.action.preparingStep': 'Preparing the first step',
  'lib.wait.waitingOn.asyncTasks': 'Background tasks: {names}',
  'lib.wait.waitingOn.asyncTasksEmpty': 'Background tasks',
  'lib.wait.waitingOn.answer': 'Waiting for answer: {text}',
  'lib.wait.waitingOn.reply': 'Your reply',
  'lib.wait.listSeparator': ', ',
  'lib.sync.syncing': 'Syncing',
  'lib.sync.syncingTitle': 'Uploading to storage; available for download when finished',
  'lib.sync.pending': 'Retry pending',
  'lib.sync.pendingTitle': 'Upload has not succeeded yet; the system will retry automatically',
  'lib.sync.lost': 'Lost',
  'lib.sync.lostTitle': 'The file was reclaimed with the environment and cannot be recovered',
  'lib.sync.lostTitleWithError': 'The file was reclaimed with the environment: {error}',
  'lib.sync.failed': 'Sync failed',
  'lib.sync.failedTitle': 'Upload failed',
  'lib.group.reason.mentioned': 'You @-mentioned it; it handled this round',
  'lib.group.reason.dispatched': 'Dispatched by the coordinator',
  'lib.group.reason.replied': 'Participated in replies this round',
  'lib.group.reason.dispatchedPending': 'Dispatched by the coordinator, waiting for a response',
  'lib.group.reason.mentionedNoResult':
    'You @-mentioned it, but it returned no result this round',
  'lib.group.reason.idle': 'Not involved this round',
  'lib.group.error.unfinished': "The session ended without receiving this bot's result",
  'lib.group.summary.done': 'Collaboration in this round is complete',
  'lib.group.summary.pending': '{count} bots have not returned and are still running',
  'lib.group.summary.failed': '{count} bots failed',
  'lib.group.summary.unfinished': '{count} bots returned no result',
  'lib.group.summary.noDispatch': 'This round has not been dispatched to any bot yet',
  'lib.delivery.stepFallback': 'Step {index}',
  'lib.delivery.summary.steps': '{completed}/{total} steps completed',
  'lib.delivery.summary.files': '{count} artifacts',
  'lib.delivery.summary.toolFailures': '{count} tool failures',
  'lib.delivery.summary.blockers': '{count} open items',
  'lib.botConfig.numberRequired': '{label} must be a number',
  'lib.botConfig.nonNegative': '{label} must be a non-negative number',
  'lib.botConfig.integerRequired': '{label} must be an integer',
  'lib.botConfig.canaryRange': '{label} must be between 0 and {max}',
  'lib.botConfig.inheritCanary':
    'The canary percentage cannot be set separately when the execution mode is "inherit" (otherwise the interruption semantics cannot be determined)',
  'lib.botConfig.priceWithoutLimit':
    'Budget will not take effect when only prices are set without any limits; please add a per-turn or session limit',
  'lib.botConfig.ruleMissingMatch': 'Approval rule {index} is missing a match pattern',
  'lib.botConfig.ruleMatchTooLong':
    'Approval rule {index} match pattern exceeds 128 characters',
  'lib.botConfig.ruleInvalidEffect': 'Approval rule {index} has an invalid effect',
  'lib.botConfig.ruleDuplicate':
    'Approval rule match pattern "{match}" is duplicated ({previous} / {current}); cannot determine the effective order',
  'lib.botConfig.inheritLabel': 'Inherited from global',
  'lib.botConfig.unsetLabel': 'Not set',
  'lib.botConfig.inheritWithValue': '{label} ({value})',
  'lib.botConfig.label.canary': 'Canary percentage',
  'lib.botConfig.label.perTurnTokens': 'Per-turn token limit',
  'lib.botConfig.label.perTurnCost': 'Per-turn cost limit',
  'lib.botConfig.label.sessionTokens': 'Session token limit',
  'lib.botConfig.label.sessionCost': 'Session cost limit',
  'lib.botConfig.label.inputPrice': 'Input price',
  'lib.botConfig.label.outputPrice': 'Output price',
  'lib.taskLedger.loadFailed': 'Failed to load task status',
  'lib.sessionRun.running': 'Running',
  'lib.sessionRun.waiting': 'Waiting for you',
  'lib.sessionRun.done': 'Completed',
  'lib.sessionStatus.running': 'Running',
  'lib.sessionStatus.pending': 'Preparing',
  'lib.sessionStatus.waiting': 'Waiting for you',
  'lib.sessionStatus.completed': 'Completed',
  'lib.sessionStatus.failed': 'Failed',
  'lib.taskType.scheduled': 'Scheduled',
  'lib.taskType.template': 'Template',
  'lib.taskType.manual': 'Manual',
  'lib.taskType.worker': 'Subtask',
  'lib.taskType.bot': 'Bot delegated',
  'lib.taskType.automation': 'Automation',
  'lib.taskType.fork': 'Fork',
} as const
