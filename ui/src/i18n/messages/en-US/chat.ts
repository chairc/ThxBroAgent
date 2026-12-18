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
 * 对话区文案(消息、输入框、思考块、工具与错误卡片)
 */
export const chat = {
  'chat.error.codeSuffix': ' ({code})',
  'chat.input.kbListLoadFailed': 'Failed to load knowledge bases',
  'chat.input.kbUpdateFailed': 'Failed to update session knowledge bases',
  'chat.input.kbRestored': 'All enabled knowledge bases restored',
  'chat.input.desktopOutdatedPickFolder':
    'This desktop client is outdated. Install or upgrade to 0.3.13+ to use "Select local folder"',
  'chat.input.folderPickerFailed': 'Failed to open the folder picker, please retry',
  'chat.input.dirAuthorizedApplying': 'Authorized, taking effect...',
  'chat.input.dirAuthorizeFailed': 'Directory authorization failed, please retry',
  'chat.input.dirConfirmInPanel':
    'Please confirm the directory authorization in the desktop connector panel...',
  'chat.input.dirRequestSent': 'Request sent, please confirm in the panel',
  'chat.input.dirRequestFailed': 'Directory authorization request failed',
  'chat.input.dirAuthorizedAndSelected': 'Directory authorized and selected as the workspace',
  'chat.input.dirAuthorizeTimeout':
    'Directory authorization timed out: the connector may be temporarily offline and the directory will take effect after it reconnects. Please retry later or check the connection status in the connector panel',
  'chat.input.folderFileLimit': 'The folder has {total} files; only the first {max} were uploaded',
  'chat.input.uploadFailed': 'Upload failed',
  'chat.input.fileUploadFailed': 'Failed to upload "{name}": {reason}',
  'chat.input.uploadSuccess': 'Uploaded {count} files successfully',
  'chat.input.uploadError': 'An error occurred while uploading files',
  'chat.input.noUploadableFiles': 'No uploadable files found in the dropped content',
  'chat.input.fileLimitExceeded': 'More than {max} files; only the first {max} were uploaded',
  'chat.input.skippedDirs': 'Skipped directories: {dirs}',
  'chat.input.emptyMessage': 'Please enter a message',
  'chat.input.placeholder': 'Assign a task or ask anything... (type / to select a skill)',
  'chat.input.placeholderWithoutSkills': 'Assign a task or ask anything...',
  'chat.modelPicker.aria': 'Select model',
  'chat.modelPicker.loading': 'Loading models...',
  'chat.modelPicker.loadFailed': 'Failed to load models',
  'chat.modelPicker.loadFailedShort': 'Models unavailable',
  'chat.modelPicker.retry': 'Retry',
  'chat.modelPicker.default': 'Default model',
  'chat.modelPicker.defaultBadge': 'Default',
  'chat.modelPicker.free': 'Free',
  'chat.modelPicker.multiplier': 'Multiplier x{value}',
  'chat.modelPicker.unavailable': 'Unavailable',
  'chat.modelPicker.quotaExhausted': 'Quota used up',
  'chat.modelPicker.notConfigured': 'No model configured',
  'chat.modelPicker.officialGroup': 'Official models',
  'chat.modelPicker.favoritesGroup': 'Favorites',
  'chat.modelPicker.personalGroup': 'My models',
  'chat.modelPicker.empty': 'No models available. Add one in settings first.',
  'chat.input.skillLoading': 'Loading skills...',
  'chat.input.noMatchingSkills': 'No matching skills',
  'chat.input.removeSkill': 'Remove skill from this turn',
  'chat.input.moreActions': 'More actions',
  'chat.input.uploadFile': 'Upload file',
  'chat.input.uploadFolder': 'Upload folder',
  'chat.input.skills': 'Skills',
  'chat.input.searchSkills': 'Search skills',
  'chat.input.searchResults': 'Search results',
  'chat.input.allSkillsByName': 'All skills (by name)',
  'chat.input.noSkillFound': 'No matching skills found',
  'chat.input.noSkillsAvailable': 'No skills available',
  'chat.input.loadingMore': 'Loading more...',
  'chat.input.allSkillsLoaded': 'All {count} skills loaded',
  'chat.input.selectFile': 'Select file',
  'chat.input.selectFolder': 'Select folder (recursively upload all files)',
  'chat.input.selectKb': 'Select searchable knowledge bases for this session',
  'chat.input.kbCount': '{count} knowledge bases',
  'chat.input.kbLabel': 'Knowledge bases',
  'chat.input.kbPanelLabel': 'Searchable knowledge bases for this session',
  'chat.input.kbRestoreAll': 'Restore all enabled knowledge bases',
  'chat.input.loadingShort': 'Loading...',
  'chat.input.noEnabledKb': 'No enabled knowledge bases',
  'chat.input.advancedToggleTitle': 'Expand or collapse local scope settings',
  'chat.input.advanced': 'Advanced',
  'chat.input.workspaceTitle': 'Local workspace: {workspace}',
  'chat.input.allAuthorizedDirs': 'All authorized directories',
  'chat.input.selectLocalFolder': 'Select local folder...',
  'chat.input.defaultModeTitle':
    'Local command default permission: Default = follow the current connector panel mode ({mode})',
  'chat.input.unknown': 'Unknown',
  'chat.input.defaultPermissionWithMode': 'Default permission ({mode})',
  'chat.input.defaultPermission': 'Default permission',
  'chat.input.sendAndQueueTitle':
    'Send and queue (runs in order after the current task finishes)',
  'chat.input.sendImmediateTitle': 'Send now (interrupts the current turn)',
  'chat.input.interrupted': 'Interrupted the current turn; sending your message',
  'chat.sendQueue.title': 'Queued messages',
  'chat.sendQueue.edit': 'Edit',
  'chat.sendQueue.remove': 'Remove',

  'chat.message.copyFailed': 'Copy failed, please select the text and copy it manually',
  'chat.message.copied': 'Copied',
  'chat.message.copyContent': 'Copy content',
  'chat.message.copy': 'Copy',
  'chat.message.usedSkills': 'Skills used',
  'chat.message.memberFailedNoReason': 'Member failed to execute (no reason returned)',
  'chat.message.executionFailed': 'Execution failed',
  'chat.message.memberFailedNamed': 'Member "{name}" failed',
  'chat.message.memberFailed': 'Member failed',
  'chat.message.answerComplete': 'This answer is complete',
  'chat.message.extractSuggestion': 'Extract it into a skill so you can reuse it next time?',
  'chat.message.extractSkillAria': 'Extract as skill',
  'chat.message.extractSkillTitle': 'Extract a skill draft from this answer',
  'chat.message.extractSkill': 'Extract as skill',
  'chat.message.saveAsSkillAria': 'Save as skill',
  'chat.message.saveAsSkillTitle':
    'Auto detection did not trigger; you can manually turn this answer into a skill draft',
  'chat.message.saveAsSkill': 'Save as skill',
  'chat.message.technicalDetails': 'Technical details',
  'chat.message.retryTurn': 'Retry this turn',
  'chat.message.stepCompleted': 'Completed step',
  'chat.message.stepRunning': 'Running step',
  'chat.message.toolCallFailed': '{tool} call did not succeed',
  'chat.message.toolFailureHint':
    'The tool did not run successfully. This may be caused by network issues, unsuitable parameters, or insufficient permissions. You can retry this turn or describe the task in another way.',

  'chat.ask.title': 'Needs your answer',
  'chat.ask.hint': 'The model is waiting for your reply',
  'chat.ask.optionsLabel': 'Choose a reply',
  'chat.ask.custom': 'Write a custom answer',
  'chat.ask.customPlaceholder': 'Type your answer…',
  'chat.ask.send': 'Send',
  'chat.ask.cancel': 'Cancel',
  'chat.ask.answered': 'Answered',

  'chat.error.action.retryTurn': 'Retry this turn',
  'chat.error.action.resumeFromHere': 'Continue from here',
  'chat.error.action.adjustBudget': 'Adjust budget',
  'chat.error.action.changeApproach': 'Try another way',
  'chat.error.action.copyDiagnostics': 'Copy diagnostics',
  'chat.error.action.openBotList': 'Back to available bots',
  'chat.error.action.newSession': 'New session',
  'chat.error.action.openPlanCredits': 'Open plan & credits',
  'chat.error.copyDiagnosticsFallback': 'Copy diagnostics info',
  'chat.error.copiedForAdmin': 'Diagnostics copied; please send it to an admin to adjust the budget',
  'chat.error.diagnosticsCopied': 'Diagnostics copied',
  'chat.error.turnIncomplete': 'This turn did not complete',
  'chat.error.why': 'Why: {hint}',
  'chat.error.technicalDetails': 'Technical details',
  'chat.error.approachDialogTitle': 'Retry in another way',
  'chat.error.approachDialogFallbackHint':
    'You can shorten it or describe it differently, then send again.',
  'chat.error.approachInputAria': 'Adjusted task description',
  'chat.error.resubmit': 'Send again',
  'chat.error.diag.errorCode': 'Error code: {code}',
  'chat.error.diag.eventId': 'Event ID: {id}',
  'chat.error.diag.time': 'Time: {time}',
  'chat.error.diag.page': 'Page: {page}',
  'chat.error.diag.detail': 'Error detail: {error}',
  'chat.error.preset.readonly.label': 'Retry in read-only mode',
  'chat.error.preset.readonly.hint':
    'Retry with read-only permission: only read and verify, without modifying files or running mutating commands.',
  'chat.error.preset.readonly.suffix':
    '\n\n(Please retry in read-only mode: only read and verify existing content, without any writes or destructive commands)',
  'chat.error.preset.narrow.label': 'Retry with a smaller scope',
  'chat.error.preset.narrow.hint':
    'Do the smallest verifiable step first, then expand once it works, so you do not spread too wide at once.',
  'chat.error.preset.narrow.suffix':
    '\n\n(Please retry with a smaller scope: only do the smallest verifiable step, give the minimal result first, then expand as needed)',
  'chat.error.preset.retool.label': 'Retry with a different toolchain',
  'chat.error.preset.retool.hint':
    'Avoid the tools or paths that failed last turn and switch to a simpler, verifiable approach.',
  'chat.error.preset.retool.suffix':
    '\n\n(Please retry with a different toolchain: do not reuse the tools or paths that failed last turn; switch to a simpler, verifiable approach)',

  'chat.attachments.fileReclaimed':
    'The file was reclaimed with the environment and cannot be recovered',
  'chat.attachments.viewAll': 'View all files in this task',

  'chat.localFiles.desktopOutdated':
    'This desktop client is outdated. Install or upgrade to 0.3.22+ to use "Open local file"',
  'chat.localFiles.openFailedCheck':
    'Failed to open the file; please make sure it is still in its original location',
  'chat.localFiles.openFailedRetry': 'Failed to open the file, please retry',
  'chat.localFiles.openTitle': '{path}\nClick to open with the system default program',
  'chat.localFiles.openAria': 'Open local file {name}',
  'chat.localFiles.cardHint': 'Local file · Click to open',

  'chat.uploadedFiles.openTitle': '{path}\nClick to preview/download the session attachment',
  'chat.uploadedFiles.downloadAria': 'Download session attachment {name}',
  'chat.uploadedFiles.cardHint': 'Session attachment · Click to download',

  'chat.thought.defaultHeader': 'Thought deeply',
  'chat.thought.chars': '{count} chars',
  'chat.thought.segmentMeta': '{count} segments · {chars}',
  'chat.thought.segment': 'Segment {index}',

  'chat.wait.fallback': 'Thinking...',
  'chat.wait.primary': '{phase} · {action} · Waited {duration}',
  'chat.wait.stalled': 'Still running. You can keep waiting or stop here for now',
  'chat.wait.stopAria': 'Stop this turn',
  'chat.wait.stop': 'Stop',

  'chat.queue.count': '{count} queued',
  'chat.queue.hint': '(runs in order after the current task finishes)',
  'chat.queue.emptyItem': '(no content)',
  'chat.queue.cancelAria': 'Cancel this queued message',

  'chat.plan.noSteps': 'No steps yet',
  'chat.plan.progress': 'Task progress',

  'chat.extractSkill.draftFailed': 'Failed to generate the skill draft',
  'chat.extractSkill.incomplete': 'Please fill in the skill name, description, and content',
  'chat.extractSkill.savedToast': 'Skill saved to "Created by me"',
  'chat.extractSkill.openCenter': 'Open skill center',
  'chat.extractSkill.saveFailed': 'Save failed',
  'chat.extractSkill.title': 'Extract as skill',
  'chat.extractSkill.preparing': 'Preparing the skill draft...',
  'chat.extractSkill.notEnoughContent':
    'Insufficient content will not be saved automatically; try a more complete answer.',
  'chat.extractSkill.namePlaceholder': 'Skill name (lowercase letters/numbers/hyphens)',
  'chat.extractSkill.descriptionPlaceholder': 'One-line description (within 60 characters)',
  'chat.extractSkill.saving': 'Saving...',
  'chat.extractSkill.save': 'Save',

  'chat.completionCheck.title': 'Completion check: {count} items still open',
  'chat.completionCheck.hintOnly':
    'For your information only; does not affect completion status',
  'chat.completionCheck.viewAria': 'View: {text}',
  'chat.completionCheck.view': 'View',
} as const
