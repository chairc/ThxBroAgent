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
 * 自动化任务文案
 */
export const automation = {
  // 通用操作
  'automation.common.operationFailed': 'Operation failed',
  'automation.common.deleteSuccess': 'Deleted',
  'automation.common.deleteFailed': 'Delete failed',
  'automation.common.edit': 'Edit',
  'automation.common.submitting': 'Submitting...',
  'automation.common.deleting': 'Deleting...',
  'automation.common.triggerFailed': 'Trigger failed',
  'automation.common.createFailed': 'Creation failed',

  // 执行状态
  'automation.status.success': 'Succeeded',
  'automation.status.failed': 'Failed',
  'automation.status.waiting': 'Waiting',
  'automation.status.running': 'Running',

  // 筛选
  'automation.filter.statusAll': 'All statuses',
  'automation.filter.all': 'All',
  'automation.trigger.manual': 'Manual',
  'automation.trigger.auto': 'Automatic',

  // 调度描述
  'automation.schedule.once': 'One-time at {time}',
  'automation.schedule.onceNoTime': 'One-time (no time set)',
  'automation.schedule.daily': 'Every day at {time}',
  'automation.schedule.weekly': 'Every {days} at {time}',
  'automation.schedule.weeklyNoDays': 'Weekly (no weekday set)',
  'automation.schedule.monthly': 'Monthly on day {day} at {time}',
  'automation.schedule.monthlyNoDay': 'Monthly (no date set)',
  'automation.schedule.cron': 'cron: {expression}',
  'automation.schedule.cronUnset': '(not set)',
  'automation.schedule.webhook': 'External event trigger (Webhook)',
  'automation.schedule.mcpEvent': 'MCP service event ({name})',
  'automation.schedule.mcpUnbound': 'No service bound',
  'automation.schedule.unknown': 'Unknown schedule',
  'automation.schedule.earlier': 'Earlier',

  // 定时任务表单
  'automation.form.name': 'Task name',
  'automation.form.namePlaceholder': 'e.g. Daily AI news briefing',
  'automation.form.scheduleType': 'Frequency',
  'automation.form.scheduleType.once': 'One-time',
  'automation.form.scheduleType.daily': 'Daily',
  'automation.form.scheduleType.weekly': 'Weekly',
  'automation.form.scheduleType.monthly': 'Monthly',
  'automation.form.scheduleType.cron': 'Custom cron',
  'automation.form.scheduleType.webhook': 'External event (Webhook)',
  'automation.form.scheduleType.mcpEvent': 'MCP service event',
  'automation.form.dayOption': 'Day {day}',
  'automation.form.mcpServerNamePlaceholder':
    'Subscribed MCP service name (required, must match the name in MCP settings)',
  'automation.form.mcpMethodsPlaceholder':
    'Notification method whitelist (comma-separated, leave empty for all notifications)',
  'automation.form.mcpKeywordPlaceholder':
    'Payload keyword filter (leave empty for no limit, case-insensitive)',
  'automation.form.directSessionPlaceholder':
    'Direct session ID (optional): inject the event into an existing session; leave empty to create a new session each time',
  'automation.form.directSessionWebhookNote':
    'After saving, the task card will show the webhook URL and signing secret',
  'automation.form.directSessionMcpNote':
    'MCP notifications matching the filters will be injected into this session',
  'automation.form.directSessionSuffix':
    '; get the session ID from the session detail page URL (the string after sessions/). It must be a session you own',
  'automation.form.quietHours': 'Quiet hours (optional)',
  'automation.form.quietHoursTo': 'to',
  'automation.form.quietHoursHint':
    'Cross-midnight is supported; events triggered during this window are skipped and recorded as SKIPPED',
  'automation.form.cidrsPlaceholder':
    'Source IP allowlist (CIDR, comma-separated, leave empty for no limit)',
  'automation.form.execEnv': 'Execution environment',
  'automation.form.execEnv.auto': 'Cloud',
  'automation.form.execEnv.localNode': 'My computer',
  'automation.form.execEnv.localNodeHint':
    'Runs on your computer; the desktop connector must be online (the run is marked as failed if offline)',
  'automation.form.execEnv.cloudHint':
    'Runs in a cloud sandbox; local file access is attached automatically when the desktop connector is online',
  'automation.form.message': 'Task instruction',
  'automation.form.messagePlaceholder':
    "e.g. Search today's AI news and generate a briefing",
  'automation.form.routine': 'Bind routine (optional)',
  'automation.form.routineNone': 'None (use the static instruction below)',
  'automation.form.routineSlots': ' ({count} slots)',
  'automation.form.routineBoundHint':
    'Rendered from the routine template when triggered (event data/date fill the slots); the instruction below is the fallback',
  'automation.form.routineUnboundHint':
    'Create reusable templates from successful sessions on the Routines page',
  'automation.form.enabled': 'Enable this task',
  'automation.form.editTitle': 'Edit scheduled task',
  'automation.form.createTitle': 'New scheduled task',
  'automation.form.nameRequired': 'Please enter a task name',
  'automation.form.messageRequired': 'Please enter a task instruction',
  'automation.form.onceTimeRequired': 'One-time tasks require an execution time',
  'automation.form.weeklyRequired': 'Weekly tasks require at least one weekday',
  'automation.form.cronRequired': 'Cron tasks require a cron expression',
  'automation.form.mcpServerRequired':
    'MCP event tasks require the subscribed MCP service name',
  'automation.form.quietHoursRequired':
    'Quiet hours require both a start and an end time',
  'automation.form.updateSuccess': 'Scheduled task updated',
  'automation.form.createSuccess': 'Scheduled task created',

  // 执行历史
  'automation.history.searchPlaceholder': 'Search task name...',
  'automation.history.total': '{count} records',
  'automation.history.page': 'Page {page} / {totalPages} ({total} records)',
  'automation.history.empty': 'No execution history',
  'automation.history.emptyHint':
    'Execution records appear here after scheduled or template tasks are triggered',
  'automation.history.loadFailed': 'Failed to load execution history',
  'automation.history.alreadyDeleted': 'Record already deleted',
  'automation.history.unknownTask': 'Unknown task',
  'automation.history.durationLabel': 'Took {duration}',
  'automation.history.deleteConfirm':
    'Delete execution record "{name}"? This cannot be undone.',

  // 任务会话执行历史
  'automation.sessionHistory.back': 'Back to task list',
  'automation.sessionHistory.total': '{count} execution records',
  'automation.sessionHistory.empty': 'No execution records',
  'automation.sessionHistory.emptyHint':
    'Execution records appear here after the task is triggered',
  'automation.sessionHistory.deleteTitle': 'Confirm deletion',
  'automation.sessionHistory.deleteConfirm':
    'Delete this execution record? This cannot be undone.',

  // 附件上传
  'automation.uploader.attachmentFallback': 'Attachment {id}',
  'automation.uploader.oversize': 'Files exceed the 50MB limit: {names}',
  'automation.uploader.uploadFailed': 'Upload failed',
  'automation.uploader.fileUploadFailed':
    'Failed to upload "{name}": {error}',
  'automation.uploader.uploadSuccess': 'Uploaded {count} files',
  'automation.uploader.uploadError': 'An error occurred during upload',
  'automation.uploader.unknownSize': 'Unknown size',

  // 模板任务列表
  'automation.template.loadFailed': 'Failed to load template tasks',
  'automation.template.total': '{count} templates',
  'automation.template.create': 'New template',
  'automation.template.empty': 'No template tasks',
  'automation.template.emptyHint':
    'Save frequently used instructions as templates and run them with tweaked parameters',
  'automation.template.attachments': 'Attachments: {count}',
  'automation.template.lastTriggered': 'Last triggered: {time}',
  'automation.template.trigger': 'Trigger',
  'automation.template.deleteConfirm':
    'Delete template "{name}"? Execution history will be deleted as well.',

  // 模板任务触发
  'automation.templateTrigger.title': 'Trigger template: {name}',
  'automation.templateTrigger.message': 'Task instruction (editable)',
  'automation.templateTrigger.messageHint':
    'Changes apply to this run only and do not affect the template',
  'automation.templateTrigger.attachments': 'Attachments (editable)',
  'automation.templateTrigger.noAttachments': 'No attachments',
  'automation.templateTrigger.triggering': 'Triggering...',
  'automation.templateTrigger.confirm': 'Confirm and run',
  'automation.templateTrigger.triggered':
    'Template triggered, redirecting to the session',
  'automation.templateTrigger.noSession':
    'Template triggered but no session was created',

  // 定时任务列表
  'automation.taskList.loadFailed': 'Failed to load scheduled tasks',
  'automation.taskList.total': '{count} scheduled tasks',
  'automation.taskList.create': 'New task',
  'automation.taskList.empty': 'No scheduled tasks',
  'automation.taskList.emptyHint':
    'Click "New task" in the top right to create your first scheduled task',
  'automation.taskList.localBadge': 'Local',
  'automation.taskList.disabledBadge': 'Disabled',
  'automation.taskList.routineBadge': 'Routine',
  'automation.taskList.webhookUrl': 'Webhook URL:',
  'automation.taskList.webhookSecret': 'Signing secret:',
  'automation.taskList.webhookUsage':
    'Usage: POST to the URL above with headers X-Webhook-Timestamp=<current unix seconds> and X-Webhook-Signature=hex(HMAC-SHA256(request body, secret))',
  'automation.taskList.directSession': 'Direct session:',
  'automation.taskList.directSessionNote':
    '(the event continues in that session without creating a new one)',
  'automation.taskList.nextRun': 'Next run: {time}',
  'automation.taskList.lastRun': 'Last run: {time}',
  'automation.taskList.runNow': 'Run now',
  'automation.taskList.triggering': 'Triggering "{name}"...',
  'automation.taskList.triggered': 'Task triggered, redirecting to the session',
  'automation.taskList.noSession': 'Task triggered but no session was created',
  'automation.taskList.enabled': 'Enabled "{name}"',
  'automation.taskList.disabled': 'Disabled "{name}"',
  'automation.taskList.deleteConfirm':
    'Delete scheduled task "{name}"? Execution history will be deleted as well.',

  // 例程列表
  'automation.routine.loadFailed': 'Failed to load routines',
  'automation.routine.total': '{count} routines',
  'automation.routine.create': 'Create from session',
  'automation.routine.empty': 'No routines',
  'automation.routine.emptyHint':
    'Turn a successful session into a parameterized task template, then bind it in scheduled tasks for reuse',
  'automation.routine.slots': '{count} slots',
  'automation.routine.bindings': 'Bound to {count} tasks',
  'automation.routine.sourceSession': 'Source: {id}…',
  'automation.routine.createdAt': 'Created: {time}',
  'automation.routine.actionsAria': 'Routine actions: {name}',
  'automation.routine.enabled': 'Enabled',
  'automation.routine.disabled':
    'Disabled (bound tasks will use static instructions)',
  'automation.routine.deleteTitle': 'Delete routine',
  'automation.routine.deleteConfirm': 'Delete routine "{name}"?',
  'automation.routine.deleteBoundNote':
    ' This routine is still bound to {count} scheduled tasks; unbind it in those tasks first.',
  'automation.routine.deleteFailed':
    'Delete failed (the routine may still be bound to tasks)',

  // 从会话创建例程
  'automation.routineCreate.title': 'Create routine from session',
  'automation.routineCreate.sessionId': 'Source session ID',
  'automation.routineCreate.sessionPlaceholder':
    'Copy from the session detail page URL (the string after sessions/)',
  'automation.routineCreate.sessionHint':
    'The system reads the successful trajectory of this session and generalizes it into a parameterized task template (variable values become slots)',
  'automation.routineCreate.name': 'Routine name',
  'automation.routineCreate.namePlaceholder': 'e.g. Daily outbound data report',
  'automation.routineCreate.sessionRequired':
    'Please enter the source session ID',
  'automation.routineCreate.nameRequired': 'Please enter a routine name',
  'automation.routineCreate.success':
    'Routine created (view the distilled template and slots on the card)',
  'automation.routineCreate.submitting': 'Distilling...',

  // 模板任务表单
  'automation.templateForm.editTitle': 'Edit template task',
  'automation.templateForm.createTitle': 'New template task',
  'automation.templateForm.name': 'Template name',
  'automation.templateForm.namePlaceholder': 'e.g. Weekly report template',
  'automation.templateForm.description': 'Template description (optional)',
  'automation.templateForm.descriptionPlaceholder':
    'Briefly describe what this template is for',
  'automation.templateForm.message': 'Preset instruction',
  'automation.templateForm.messagePlaceholder':
    "e.g. Generate this week's work report with completed items and next week's plan",
  'automation.templateForm.nameRequired': 'Please enter a template name',
  'automation.templateForm.messageRequired':
    'Please enter the preset instruction',
  'automation.templateForm.updateSuccess': 'Template task updated',
  'automation.templateForm.createSuccess': 'Template task created',

  // 管理面板
  'automation.panel.title': 'Automations',
  'automation.panel.description':
    'Configure and manage automation tasks so the system runs workflows on schedule',
  'automation.panel.ariaLabel': 'Automation views',
  'automation.panel.scheduled': 'Configured',
  'automation.panel.history': 'Run history',
  'automation.panel.template': 'Task templates',
  'automation.panel.routine': 'Routines',
} as const
