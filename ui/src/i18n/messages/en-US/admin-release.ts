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
 * 管理端：桌面版本发布、回放与孤立资产
 */
export const adminRelease = {
  'admin.release.title': 'Desktop version management',
  'admin.release.description':
    'Upload an EXE installer to publish a new version: the desktop app compares versions on startup and guides users to download the upgrade',
  'admin.release.noReadPermission': 'You do not have permission to view desktop releases.',
  'admin.release.readonlyHint': 'Read-only: you can view releases but cannot publish or delete them.',
  'admin.release.action.refresh': 'Refresh',

  'admin.release.toast.refreshed': 'Refreshed',
  'admin.release.toast.loadFailed': 'Failed to load release history',
  'admin.release.toast.published':
    'Version {version} published; the desktop app will prompt for the upgrade on next launch',
  'admin.release.toast.publishFailed': 'Failed to publish',
  'admin.release.toast.deleted': 'Deleted the release record for version {version}',
  'admin.release.toast.deleteFailed': 'Failed to delete',

  'admin.release.upload.sectionTitle': 'Publish a new version',
  'admin.release.upload.versionPlaceholder': 'Version (must match the installer, e.g. 0.3.24)',
  'admin.release.upload.fileLabel': 'Installer',
  'admin.release.upload.fileEmpty': 'Choose an .exe file (none selected)',
  'admin.release.upload.notesPlaceholder':
    'Release notes (shown to users in the upgrade prompt; optional)',
  'admin.release.upload.uploading': 'Uploading...',
  'admin.release.upload.submit': 'Publish version',
  'admin.release.upload.versionInvalid':
    'Version must be three numeric parts in x.y.z format (e.g. 0.3.24)',
  'admin.release.upload.fileRequired': 'Choose an EXE installer file',
  'admin.release.upload.fileTypeInvalid': 'Only .exe installers are supported',

  'admin.release.history.title': 'Release history',
  'admin.release.history.emptyTitle': 'No versions published yet',
  'admin.release.history.emptyHint':
    'After you upload an EXE installer, desktop users will receive an upgrade prompt',
  'admin.release.history.col.version': 'Version',
  'admin.release.history.col.file': 'Installer',
  'admin.release.history.col.size': 'Size',
  'admin.release.history.col.notes': 'Release notes',
  'admin.release.history.col.publishedAt': 'Published',
  'admin.release.history.col.actions': 'Actions',
  'admin.release.history.latest': 'Latest',

  'admin.release.delete.confirm':
    'Delete the release record for version {version}? After deletion the desktop app will no longer prompt for this version (the OSS installer is kept).',

  'admin.release.replay.noUserMessage': '(No user message summary)',
  'admin.release.replay.roundMeta': '{duration}s · {events} events · {tools} tools',
  'admin.release.replay.planMeta': 'Plan "{title}" · {count} steps',
  'admin.release.replay.stepFallback': 'Step {id}',
  'admin.release.replay.roundTools': 'Round-level tools',
  'admin.release.replay.thinking': 'Thinking turns ×{count}',
  'admin.release.replay.heartbeat': 'Heartbeats ×{count}',
  'admin.release.replay.asyncWait': 'Async waits ×{count}',
  'admin.release.replay.loadFailed': 'Failed to load replay view',
  'admin.release.replay.loading': 'Loading replay view...',
  'admin.release.replay.summary': '{events} events / {rounds} rounds',
  'admin.release.replay.preamble': 'Preamble {count}',
  'admin.release.replay.completenessAnomaly': 'Completeness anomaly: {grouped}/{total}',
  'admin.release.replay.empty': 'This session has no conversation rounds yet',

  'admin.release.orphan.title': 'Orphan asset report',
  'admin.release.orphan.noReadPermission': 'You do not have permission to view orphan assets.',
  'admin.release.orphan.readonlyHint': 'Read-only: you can view orphan assets but cannot archive them.',
  'admin.release.orphan.description':
    'Inventories assets whose owner no longer exists, {count} in total. This page is read-only and will not delete any data automatically.',
  'admin.release.orphan.action.archive': 'Archive orphan skills',
  'admin.release.orphan.itemCount': '{count} items',
  'admin.release.orphan.group.skills.label': 'Personal skills',
  'admin.release.orphan.group.skills.hint':
    'The owner user no longer exists; these can be archived in bulk (no data deleted, recoverable)',
  'admin.release.orphan.group.bots.label': 'Bots',
  'admin.release.orphan.group.bots.hint':
    'The owner no longer exists; transfer or archive must be decided manually',
  'admin.release.orphan.group.mcp.label': 'Self-hosted MCP',
  'admin.release.orphan.group.mcp.hint':
    'The owner no longer exists; config and secrets remain, consider transferring or deleting',
  'admin.release.orphan.group.a2a.label': 'Self-hosted A2A',
  'admin.release.orphan.group.a2a.hint':
    'The owner no longer exists; credentials remain, consider transferring or deleting',
  'admin.release.orphan.group.bindings.label': 'Session-Bot bindings',
  'admin.release.orphan.group.bindings.hint':
    'The bound Bot has been deleted; the session still opens, only the binding is invalid',
  'admin.release.orphan.toast.loadFailed': 'Failed to load the orphan asset report',
  'admin.release.orphan.toast.archived': 'Archived {count} orphan skills',
  'admin.release.orphan.toast.archiveFailed': 'Failed to archive orphan skills',
  'admin.release.orphan.archive.confirm':
    'Archives {count} personal skills whose owner no longer exists. Archiving is a soft delete; data is retained and can be recovered.',
  'admin.release.orphan.archive.confirmText': 'Confirm archive',
} as const
