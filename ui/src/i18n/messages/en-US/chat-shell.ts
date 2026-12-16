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
 * 对话外壳文案(会话详情视图、工具活动状态、计划/思考/协作面板)
 *
 * 键名仍以 `chat.` 开头, 仅文件拆分以降低并行迁移冲突。
 */
export const chatShell = {
  // 会话/Worker/成员通用状态
  'chat.status.pending': 'Preparing',
  'chat.status.running': 'Running',
  'chat.status.waiting': 'Waiting for input',
  'chat.status.completed': 'Completed',
  'chat.status.idle': 'Standby',
  'chat.status.failed': 'Failed',
  'chat.status.unfinished': 'No response',

  // 会话详情视图
  'chat.detail.thinking': 'Thinking...',
  'chat.detail.sendFailed': 'Failed to send message',
  'chat.detail.sendRetry': 'Failed to send. Please try again.',
  'chat.detail.noRetryMessage': 'No user message available to retry',
  'chat.detail.retryFailed': 'Retry failed. Please try again later.',
  'chat.detail.restartFailed': 'Failed to restart. Please try again later.',
  'chat.detail.stopped': 'Task stopped',
  'chat.detail.interrupted': 'This response was interrupted',
  'chat.detail.stopFailed': 'Failed to stop the task',
  'chat.detail.renameFailed': 'Rename failed. Please try again.',
  'chat.detail.renamed': 'Renamed',
  'chat.detail.forkCreated': 'Fork created',
  'chat.detail.unknownError': 'Unknown error',
  'chat.detail.forkFailed': 'Fork failed: {message}',
  'chat.detail.busyHint': 'Task in progress: you can queue it or start a new session',
  'chat.detail.loadFailed': 'Failed to load',
  'chat.detail.networkError': 'Network connection failed. Please check your network settings.',
  'chat.detail.relogin': 'Sign in again',
  'chat.detail.sessionNotFound': 'Task not found',
  'chat.detail.empty': 'No conversation yet',
  'chat.detail.emptyHint': 'Enter a task or question below to start a new conversation',
  'chat.detail.readOnly':
    "Read-only mode - super admin viewing another user's session. Sending messages and stopping tasks are disabled.",
  'chat.detail.scrollToBottom': 'Back to bottom',
  'chat.detail.preparingEnv': 'Preparing the runtime environment...',
  'chat.detail.resumePrompt':
    'Continue from the last interruption and do not repeat completed work.',

  // 执行过程总折叠条
  'chat.processGroup.title': 'Execution process',
  'chat.processGroup.replies': '{count} intermediate replies',
  'chat.processGroup.steps': '{count} steps',

  // Worker 并行子任务面板
  'chat.worker.title': 'Worker parallel subtasks',
  'chat.worker.summary': 'Worker parallel subtasks {completed}/{total} done',
  'chat.worker.progress': '{completed} / {total} done',

  // 运行中继续派活
  'chat.dispatch.queued': 'Queued after the current task',
  'chat.dispatch.startedNew': 'Started in a new task',
  'chat.dispatch.failed': 'Failed to dispatch. Please try again.',
  'chat.dispatch.running': 'Task in progress',
  'chat.dispatch.queue': 'Queue',
  'chat.dispatch.newSession': 'New session',
  'chat.dispatch.queueHint': 'Runs in order once the current task finishes.',
  'chat.dispatch.newSessionHint':
    'Starts immediately in a new session; the current task is unaffected.',
  'chat.dispatch.queuePlaceholder': 'Describe the goal to continue...',
  'chat.dispatch.newSessionPlaceholder': 'Describe the goal for the new session...',
  'chat.dispatch.submitting': 'Submitting...',
  'chat.dispatch.queueSubmit': 'Queue',
  'chat.dispatch.createAndStart': 'Create and start',

  // 群 Bot 协作面板
  'chat.group.title': 'Group bot collaboration',
  'chat.group.role.coordinator': 'Coordinator',
  'chat.group.role.member': 'Member',
  'chat.group.failureReason': 'Failure reason',
  'chat.group.failureFallback': 'This bot failed without a specific reason',

  // 交付凭据卡
  'chat.evidence.kind.step': 'Step',
  'chat.evidence.kind.tool': 'Tool',
  'chat.evidence.kind.file': 'File',
  'chat.evidence.kind.blocker': 'Open item',
  'chat.evidence.summary': 'Delivery summary: {summary}',
  'chat.evidence.hint': 'Review before wrapping up',
  'chat.evidence.steps': 'Plan steps: {completed} of {total} done',
  'chat.evidence.files': 'Delivered files: {total} (ready {synced})',
  'chat.evidence.filesPending': 'Delivered files: {total} (ready {synced}, syncing {pending})',
  'chat.evidence.toolsFailed': 'Tool calls: {total}, {failed} failed',
  'chat.evidence.tools': 'Tool calls: {total}, no failures',
  'chat.evidence.blockers': 'Open items: {count} (see the completion check below)',
  'chat.evidence.groupCount': '{label}: {count} / {total}',
  'chat.evidence.truncated': 'Up to {limit} items per category; see the timeline for the rest',

  // 工具活动状态(事件流中的一行提示)
  'chat.tool.readingFile': 'Reading file {path}',
  'chat.tool.readingFileGeneric': 'Reading file',
  'chat.tool.writingFile': 'Writing file {path}',
  'chat.tool.writingFileGeneric': 'Writing file',
  'chat.tool.replacingFile': 'Replacing content in {path}',
  'chat.tool.replacingFileGeneric': 'Replacing file content',
  'chat.tool.searchingInFile': 'Searching in {path}',
  'chat.tool.searchingInFileGeneric': 'Searching in file',
  'chat.tool.findingFiles': 'Finding files in {path}',
  'chat.tool.findingFilesGeneric': 'Finding files',
  'chat.tool.listingDir': 'Listing directory {path}',
  'chat.tool.listingDirGeneric': 'Listing directory',
  'chat.tool.visitingFile': 'Accessing file {path}',
  'chat.tool.visitingFileGeneric': 'Accessing file',
  'chat.tool.visitingDir': 'Accessing directory {path}',
  'chat.tool.viewingPage': 'Viewing the current page',
  'chat.tool.openingPage': 'Opening page {url}',
  'chat.tool.openingPageGeneric': 'Opening page',
  'chat.tool.restartingBrowser': 'Restarting the browser and opening {url}',
  'chat.tool.restartingBrowserGeneric': 'Restarting the browser',
  'chat.tool.clicking': 'Clicking a page element',
  'chat.tool.typing': 'Typing content',
  'chat.tool.movingMouse': 'Moving the mouse',
  'chat.tool.pressingKey': 'Pressing key {key}',
  'chat.tool.pressingKeyGeneric': 'Pressing a key',
  'chat.tool.selectingOption': 'Selecting a dropdown option',
  'chat.tool.scrollingUp': 'Scrolling up',
  'chat.tool.scrollingDown': 'Scrolling down',
  'chat.tool.consoleExec': 'Running a console script',
  'chat.tool.consoleView': 'Viewing console output',
  'chat.tool.usingBrowser': 'Browsing a page in the browser',
  'chat.tool.searching': 'Searching for {query}',
  'chat.tool.searchingGeneric': 'Searching',
  'chat.tool.researching': 'Researching {query}',
  'chat.tool.researchingGeneric': 'Researching',
  'chat.tool.executingCommand': 'Running command {command}',
  'chat.tool.executingCommandGeneric': 'Running command',
  'chat.tool.viewingCommandOutput': 'Viewing command output',
  'chat.tool.waitingForCommand': 'Waiting for the command to finish',
  'chat.tool.commandInput': 'Sending input to the command',
  'chat.tool.killingProcess': 'Terminating process',
  'chat.tool.fetchingAgents': 'Fetching remote agents',
  'chat.tool.callingAgent': 'Calling remote agent: {query}',
  'chat.tool.callingAgentGeneric': 'Calling remote agent',
  'chat.tool.delegatingAgents': 'Delegating {count} remote agent tasks in parallel',
  'chat.tool.delegatingAgentsGeneric': 'Delegating remote agents in parallel',
  'chat.tool.callingAgentShort': 'Calling agent',
  'chat.tool.searchingKb': 'Searching the knowledge base: {query}',
  'chat.tool.searchingKbGeneric': 'Searching the knowledge base',
  'chat.tool.listingKb': 'Fetching knowledge bases',
  'chat.tool.visitingKb': 'Accessing the knowledge base',
  'chat.tool.searchingMcp': 'Searching MCP tools: {query}',
  'chat.tool.searchingMcpGeneric': 'Searching MCP tools',
  'chat.tool.mcpToolDetail': 'Viewing MCP tool details: {name}',
  'chat.tool.mcpToolDetailGeneric': 'Viewing MCP tool details',
  'chat.tool.mcpCall': 'Executing {name} via MCP',
  'chat.tool.mcpCallGeneric': 'Executing an operation via MCP',
  'chat.tool.generic': 'Performing an operation',
} as const
