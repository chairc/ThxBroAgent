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
 * 会话列表、删除/重命名提示与终局通知文案
 */
export const sessions = {
  'sessions.rename.success': 'Renamed to "{title}"',
  'sessions.rename.failed': 'Rename failed. Please try again.',
  'sessions.rename.title': 'Rename task',
  'sessions.rename.description':
    'Only the display name in the list and header changes; the task content is not affected.',
  'sessions.rename.inputAria': 'Task name',
  'sessions.rename.placeholder': 'Enter a task name',
  'sessions.rename.saving': 'Saving...',
  'sessions.delete.title': 'Delete this task?',
  'sessions.delete.description':
    'After deletion, all chat history under this task will be permanently removed and cannot be recovered. Uploaded and generated files will no longer be viewable or downloadable.',
  'sessions.delete.deleting': 'Deleting...',
  'sessions.untitled': 'New task',
  'sessions.item.noMessages': 'No messages yet',
  'sessions.item.unreadDot': 'Unread messages',
  'sessions.item.moveToProject': 'Move to project',
  'sessions.item.moveOut': 'Remove from project',
  'sessions.item.taskCount': '{count} runs',
  'sessions.delete.success': 'Deleted task "{title}"',
  'sessions.delete.failed': 'Failed to delete task "{title}". Please try again.',
  'sessions.scheduled.defaultName': 'Scheduled task',
  'sessions.taskDelete.success': 'Deleted all sessions of scheduled task "{name}"',
  'sessions.taskDelete.failed': 'Failed to delete sessions of scheduled task "{name}". Please try again.',
  'sessions.taskDelete.title': 'Delete all sessions of this scheduled task?',
  'sessions.taskDelete.description':
    'After deletion, all run records and chat history under this scheduled task will be permanently removed and cannot be recovered.',
  'sessions.move.success': 'Moved to project "{name}"',
  'sessions.move.removed': 'Removed from the project',
  'sessions.move.failed': "Failed to change the session's project. Please try again.",
  'sessions.loadFailed': 'Failed to load',
  'sessions.empty.project': 'No conversations in this project',
  'sessions.empty': 'No tasks yet',
  'sessions.queued.position': 'Queued after the current task (position {position})',
  'sessions.queued': 'Queued after the current task',
  'sessions.notify.task': 'Task',
  'sessions.notify.completed': '{title} · Completed',
  'sessions.notify.error': '{title} · Something went wrong',
  'sessions.notify.completedBody': 'Click to view the result',
  'sessions.notify.errorBody': 'Click to view details and retry',
  'sessions.streamError': 'Stream error',
  'sessions.header.newTask': 'New task',
  'sessions.header.editTitle': 'Click to edit the title',
  'sessions.header.untitled': 'Untitled task',
  'sessions.header.fork': 'Fork task',
  'sessions.header.forkTitle': 'Fork task: create a new task and rerun from before the last round',
  'sessions.header.openRemote': 'Open remote desktop',
  'sessions.header.filesTitle': 'All files in this task',
  'sessions.header.noFiles': 'No files',
  'sessions.header.uploadedFiles': 'Files I uploaded ({count})',
  'sessions.header.processFiles': 'Process files ({count})',
  'sessions.header.downloadFile': 'Download {filename}',
  'sessions.header.notDownloadable': '{filename} cannot be downloaded',
  'sessions.header.downloaded': 'Downloaded "{filename}"',
  'sessions.header.downloadFailed': 'Download failed',
  'sessions.header.downloadFileFailed': 'Failed to download "{filename}": {msg}',
  'sessions.fork.title': 'Fork task',
  'sessions.fork.description':
    'A new task will be created by copying the entire conversation history before the last user message (the last round is discarded). Use it to rerun a failed task or try a different approach; to run immediately, enter a resume instruction below.',
  'sessions.fork.resumeAria': 'Resume instruction (optional)',
  'sessions.fork.resumePlaceholder':
    'Resume instruction (optional): leave blank to wait for your input; fill it in to run immediately after forking',
  'sessions.fork.creating': 'Forking...',
  'sessions.fork.confirm': 'Create forked task',
  'sessions.projectForm.description':
    'Projects group conversations; you can move conversations into a project from the task list.',
  'sessions.projectForm.nameLabel': 'Project name',
  'sessions.projectForm.namePlaceholder': 'Enter a project name',
  'sessions.projectForm.submitting': 'Processing...',
  'sessions.notify.untitled': 'Untitled task',
  'sessions.notify.completedInline': '{title} completed',
  'sessions.notify.view': 'View',
  'sessions.loadListFailed': 'Failed to load sessions',
} as const
