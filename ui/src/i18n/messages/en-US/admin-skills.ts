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
 * 管理端：技能与内容治理
 */
export const adminSkills = {
  'admin.skills.action.refresh': 'Refresh',
  'admin.skills.action.close': 'Close',

  'admin.skills.pagination.prev': 'Previous',
  'admin.skills.pagination.next': 'Next',
  'admin.skills.pagination.page': 'Page {page} / {totalPages} ({total} total)',

  'admin.skills.toast.refreshed': 'Refreshed',
  'admin.skills.common.noDescription': '(No description)',
  'admin.skills.common.none': 'N/A',

  'admin.skills.scope.personal.label': 'Personal skills',
  'admin.skills.scope.personal.hint': 'Created by users or extracted from chats, isolated by owner',
  'admin.skills.scope.system.label': 'System skills',
  'admin.skills.scope.system.hint':
    'Built-in capabilities, globally active, can be enabled, disabled, and edited',
  'admin.skills.scope.public.label': 'Public skills',
  'admin.skills.scope.public.hint': 'Skills shared with all users',
  'admin.skills.scope.workspace.label': 'Workspace skills',
  'admin.skills.scope.workspace.hint': 'Skills shared within a workspace',

  'admin.skills.source.builtin': 'Built-in',
  'admin.skills.source.userCreated': 'User-created',
  'admin.skills.source.conversationSummary': 'Extracted from chat',
  'admin.skills.source.imported': 'Imported',

  'admin.skills.status.draft': 'Draft',
  'admin.skills.status.published': 'Published',
  'admin.skills.status.archived': 'Archived',
  'admin.skills.status.enabled': 'Enabled',
  'admin.skills.status.disabled': 'Disabled',

  'admin.skills.management.aria.scopeTabs': 'Skill scopes',
  'admin.skills.management.noReadPermission': 'You do not have permission to view skill management.',
  'admin.skills.management.readonlyHint': 'Read-only: you can view skills but cannot edit them.',
  'admin.skills.management.action.importReport': 'Import report',
  'admin.skills.management.searchPlaceholder': 'Search {label} name / description / category',
  'admin.skills.management.empty.noMatch': 'No {label} matched',
  'admin.skills.management.empty.none': 'No {label} yet',
  'admin.skills.management.empty.adjustQuery': 'Try different keywords',
  'admin.skills.management.empty.hint':
    'Skills appear here automatically when created, imported, or extracted from chats',
  'admin.skills.management.detailTitle': 'View "{name}" details',
  'admin.skills.management.owner.title': 'Owner: {owner}',
  'admin.skills.management.owner.short': 'Owner {id}',
  'admin.skills.management.usage': 'Used {uses} times · {rate}% success',
  'admin.skills.management.noUsage': 'v{version} · No usage yet',
  'admin.skills.management.action.versions': 'Versions',
  'admin.skills.management.action.versionsTitle': 'Version history',
  'admin.skills.management.action.edit': 'Edit',
  'admin.skills.management.paginationAria': 'Skill pagination',

  'admin.skills.edit.title': 'Edit skill - {name}',
  'admin.skills.edit.loading': 'Loading skill details...',
  'admin.skills.edit.description': 'Description',
  'admin.skills.edit.category': 'Category',
  'admin.skills.edit.keywords': 'Keywords (comma-separated)',
  'admin.skills.edit.fileExtensions': 'File extensions (comma-separated)',
  'admin.skills.edit.content': 'SKILL.md content (Markdown)',
  'admin.skills.edit.preview': 'Rendered preview',
  'admin.skills.edit.noContent': '(No content)',
  'admin.skills.edit.metaScope': 'Scope: {scope}; ',
  'admin.skills.edit.metaOwner': 'Owner: {owner}; ',
  'admin.skills.edit.note':
    'Saving writes to the database and creates a new version; history can be viewed and rolled back under "Versions".',
  'admin.skills.edit.saving': 'Saving...',
  'admin.skills.edit.toast.descriptionRequired': 'Description cannot be empty',
  'admin.skills.edit.toast.contentRequired': 'Content cannot be empty',
  'admin.skills.edit.toast.saved': 'Skill "{name}" updated (saved as a new version)',
  'admin.skills.edit.toast.saveFailed': 'Failed to save',

  'admin.skills.detail.noContent': '(No content)',
  'admin.skills.detail.keywords': 'Keywords:',
  'admin.skills.detail.fileExtensions': 'File extensions:',
  'admin.skills.detail.owner': 'Owner:',
  'admin.skills.detail.updatedAt': 'Updated:',
  'admin.skills.detail.contentTitle': 'Skill content',
  'admin.skills.detail.assets': 'Assets ({count})',
  'admin.skills.detail.listSeparator': ', ',

  'admin.skills.versions.title': 'Version history - {name}',
  'admin.skills.versions.empty': 'No version records yet',
  'admin.skills.versions.viewContent': 'View content',
  'admin.skills.versions.setCurrent': 'Set as current version',
  'admin.skills.versions.publish': 'Publish current skill',
  'admin.skills.versions.toast.loadFailed': 'Failed to load version history',
  'admin.skills.versions.toast.contentFailed': 'Failed to load version content',
  'admin.skills.versions.toast.published': 'Published "{name}"',
  'admin.skills.versions.toast.publishFailed': 'Failed to publish',
  'admin.skills.versions.toast.rolledBack': 'Created new version v{version}',
  'admin.skills.versions.toast.rollbackFailed': 'Rollback failed',

  'admin.skills.report.title': 'Skill migration import report',
  'admin.skills.report.toast.loadFailed': 'Failed to load migration report',

  'admin.skills.management.toast.loadFailed': 'Failed to load skills',
  'admin.skills.management.toast.enabled': 'Enabled "{name}"',
  'admin.skills.management.toast.disabled': 'Disabled "{name}"',
  'admin.skills.management.toast.actionFailed': 'Action failed',
  'admin.skills.management.toast.detailLoadFailed': 'Failed to load skill details',

  'admin.skills.review.tab.pending.label': 'Pending review',
  'admin.skills.review.tab.pending.hint':
    'Submitted by the owner for public visibility; visible to others after approval',
  'admin.skills.review.tab.approved.label': 'Approved',
  'admin.skills.review.tab.approved.hint': 'Converted to public skills',
  'admin.skills.review.tab.rejected.label': 'Rejected',
  'admin.skills.review.tab.rejected.hint':
    'Reverted to personal skills; the rejection reason is sent to the author',
  'admin.skills.review.status.pending': 'Pending review',
  'admin.skills.review.status.approved': 'Approved',
  'admin.skills.review.status.rejected': 'Rejected',
  'admin.skills.review.toast.loadFailed': 'Failed to load review queue',
  'admin.skills.review.toast.approved': '"{name}" approved and now visible to other users',
  'admin.skills.review.toast.approveFailed': 'Failed to approve',
  'admin.skills.review.toast.reasonRequired':
    'A rejection reason is required so the author can revise and resubmit',
  'admin.skills.review.toast.rejected': 'Rejected "{name}"; the reason was recorded and sent to the author',
  'admin.skills.review.toast.rejectFailed': 'Failed to reject',
  'admin.skills.review.empty.pending': 'No skills awaiting review',
  'admin.skills.review.empty.records': 'No {label} records',
  'admin.skills.review.reason': 'Review note: {reason}',
  'admin.skills.review.action.approve': 'Approve',
  'admin.skills.review.action.reject': 'Reject',
  'admin.skills.review.owner': 'Owner ID: {owner} · Submitted: {time}',
  'admin.skills.review.paginationAria': 'Skill review pagination',
  'admin.skills.review.noReadPermission': 'You do not have permission to view content review.',
  'admin.skills.review.readonlyHint': 'Read-only: you can view the review queue but cannot review items.',
  'admin.skills.review.reject.title': 'Reject "{name}"',
  'admin.skills.review.reject.description':
    'After rejection the skill reverts to a personal skill and the reason is sent to the author verbatim; describe what needs to change.',
  'admin.skills.review.reject.placeholder':
    'Rejection reason (required, e.g. the description is too vague; add applicable scenarios and prerequisites)',
  'admin.skills.review.reject.submitting': 'Submitting...',
  'admin.skills.review.reject.confirm': 'Confirm rejection',

  'admin.skills.governance.memoryStatus.active': 'Active',
  'admin.skills.governance.memoryStatus.archived': 'Archived',
  'admin.skills.governance.skillStatus.enabled': 'Active',
  'admin.skills.governance.skillStatus.disabled': 'Disabled',
  'admin.skills.governance.toast.loadFailed': 'Failed to load governance data',
  'admin.skills.governance.toast.memoryArchived': 'Memory archived',
  'admin.skills.governance.toast.skillArchived': 'Skill archived',
  'admin.skills.governance.toast.disposeFailed': 'Action failed',
  'admin.skills.governance.section.memories': 'User memories ({count})',
  'admin.skills.governance.section.skills': 'Personal skills ({count})',
  'admin.skills.governance.aria.sections': 'Content governance sections',
  'admin.skills.governance.filter.activeOnly': 'Active only',
  'admin.skills.governance.loading': 'Loading…',
  'admin.skills.governance.noReadPermission': 'You do not have permission to view content governance.',
  'admin.skills.governance.readonlyHint': 'Read-only: you can view governance items but cannot moderate them.',
  'admin.skills.governance.empty.memories': 'No active user memories',
  'admin.skills.governance.empty.skills': 'No active personal skills',
  'admin.skills.governance.userLine': 'User {id}… · {source} · {time}',
  'admin.skills.governance.source.manual': 'Added manually',
  'admin.skills.governance.action.archive': 'Archive',
  'admin.skills.governance.confirm.memory':
    "Archive this memory? The user's sessions will no longer inject or retrieve this content.",
  'admin.skills.governance.confirm.skill':
    'Archive this personal skill? The guide of the same name will no longer take effect; matching falls back to system skills.',

  'admin.skills.contentReview.tab.skills.label': 'Skill review',
  'admin.skills.contentReview.tab.skills.hint':
    'Review queue for skills submitted for public visibility; visible to others only after approval',
  'admin.skills.contentReview.aria.tabs': 'Content review categories',
} as const
