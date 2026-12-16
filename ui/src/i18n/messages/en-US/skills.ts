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
 * 技能中心文案
 */
export const skills = {
  'skills.manager.title': 'Skill center',
  'skills.manager.description':
    'Manage reusable task methods in one place: search, install, favorite, create, and upload skill packages. Editing creates a new version, and history can be rolled back.',
  'skills.manager.loading': 'Loading…',
  'skills.manager.loadMore': 'Loading more…',
  'skills.manager.loadedAll': 'All {count} skills loaded',
  'skills.manager.emptyAll': 'No matching skills.',
  'skills.manager.emptyCategory': 'No skills in this category.',
  'skills.manager.disabled': 'Disabled',
  'skills.manager.stats': '{installs} installs · {favorites} favorites · {uses} uses',
  'skills.manager.updatedAt': 'Updated {time}',
  'skills.manager.searchPlaceholder': 'Search skill name / description / category',

  'skills.manager.tab.all': 'All skills',
  'skills.manager.tab.created': 'Created by me',
  'skills.manager.tab.installed': 'Installed',
  'skills.manager.tab.favorites': 'Favorites',

  'skills.manager.source.builtin': 'Built-in',
  'skills.manager.source.userCreated': 'User-created',
  'skills.manager.source.conversationSummary': 'Extracted from chat',
  'skills.manager.source.imported': 'Imported',

  'skills.manager.scope.system': 'System',
  'skills.manager.scope.personal': 'Personal',
  'skills.manager.scope.public': 'Public',
  'skills.manager.scope.workspace': 'Workspace',

  'skills.manager.reviewStatus.draft': 'Not submitted',
  'skills.manager.reviewStatus.pending': 'In review',
  'skills.manager.reviewStatus.approved': 'Approved',
  'skills.manager.reviewStatus.rejected': 'Rejected',

  'skills.manager.action.uploadPackage': 'Upload skill package',
  'skills.manager.action.newSkill': 'New skill',
  'skills.manager.action.detail': 'Details',
  'skills.manager.action.install': 'Install',
  'skills.manager.action.uninstall': 'Uninstall',
  'skills.manager.action.edit': 'Edit',
  'skills.manager.favorite.add': 'Add to favorites',
  'skills.manager.favorite.remove': 'Remove from favorites',

  'skills.manager.toast.loadFailed': 'Failed to load skills',
  'skills.manager.toast.detailLoadFailed': 'Failed to load skill details',
  'skills.manager.toast.installed': 'Installed "{name}"',
  'skills.manager.toast.uninstalled': 'Uninstalled "{name}"',
  'skills.manager.toast.actionFailed': 'Action failed',
  'skills.manager.toast.invalidName':
    'Skill names may only contain lowercase letters, digits, and hyphens, and must start with a letter or digit',
  'skills.manager.toast.descriptionRequired': 'Please enter a one-line description (up to 60 characters)',
  'skills.manager.toast.contentRequired': 'Please enter the skill content (operating guide)',
  'skills.manager.toast.created': 'Skill created',
  'skills.manager.toast.savedNewVersion': 'Saved and created a new version',
  'skills.manager.toast.saveFailed': 'Failed to save',
  'skills.manager.toast.archived': 'Skill archived',
  'skills.manager.toast.deleteFailed': 'Failed to delete',
  'skills.manager.toast.reviewSubmitted':
    'Submitted for review. Other users will see it after an admin approves; until then only you can see it',
  'skills.manager.toast.reviewSubmitFailed': 'Failed to submit for review',
  'skills.manager.toast.packageParseFailed': 'Failed to parse skill package',
  'skills.manager.toast.packageSaved': 'Skill package saved (scripts were not executed)',
  'skills.manager.toast.versionLoadFailed': 'Failed to load version',
  'skills.manager.toast.rollbackSuccess': 'Rolled back and created a new version',
  'skills.manager.toast.rollbackFailed': 'Rollback failed',

  'skills.manager.detail.publicReview': 'Public review:',
  'skills.manager.detail.rejectReason': 'Rejection reason: {reason}',
  'skills.manager.detail.hint.pending':
    'Submitted and awaiting admin review. Until approved it is visible only to you; please do not submit again.',
  'skills.manager.detail.hint.approved': 'Approved and visible to other users.',
  'skills.manager.detail.hint.rejected':
    'Revise according to the rejection reason, then submit for review again.',
  'skills.manager.detail.hint.draft':
    'Currently visible only to you; it becomes visible to other users after approval.',
  'skills.manager.detail.reviewSubmit': 'Submit for public review',
  'skills.manager.detail.currentContent': 'Current content',
  'skills.manager.detail.noContent': '(No content)',
  'skills.manager.detail.assets': 'Assets',
  'skills.manager.detail.versionHistory': 'Version history',
  'skills.manager.detail.viewContent': 'View content',
  'skills.manager.detail.rollbackTo': 'Roll back to this version',
  'skills.manager.detail.close': 'Close',

  'skills.manager.form.titleEdit': 'Edit skill (new version)',
  'skills.manager.form.namePlaceholder': 'Skill name (lowercase letters / digits / hyphens)',
  'skills.manager.form.descriptionPlaceholder': 'One-line description (up to 60 characters)',
  'skills.manager.form.categoryPlaceholder': 'Category (optional)',
  'skills.manager.form.tagsPlaceholder': 'Tags, comma-separated (optional)',
  'skills.manager.form.contentPlaceholder':
    'Skill content (Markdown guide: goal / prerequisites / steps / notes)',
  'skills.manager.form.quotaHint':
    'Personal skills are capped at 5. When you reach the limit, archive unused skills first or contact a super admin to adjust the quota.',
  'skills.manager.form.saving': 'Saving…',
  'skills.manager.form.saveNewVersion': 'Save and create new version',
  'skills.manager.form.saveSkill': 'Save skill',

  'skills.manager.upload.pickZip': 'Choose ZIP',
  'skills.manager.upload.pickDirectory': 'Choose skill folder',
  'skills.manager.upload.hint':
    'The package must contain SKILL.md, with assets under scripts/, references/, assets/, templates/, and examples/. Packages are only saved and reviewed; scripts are not executed automatically.',
  'skills.manager.upload.parsing': 'Parsing…',
  'skills.manager.upload.name': 'Skill name:',
  'skills.manager.upload.description': 'Description:',
  'skills.manager.upload.assetCount': '{count} assets',
  'skills.manager.upload.confirm': 'Save',

  'skills.manager.delete.title': 'Delete skill?',
  'skills.manager.delete.description':
    'Delete skill {name}? This is a soft delete/archive; version history and usage stats will be kept.',

  'skills.manager.review.confirm': 'Submit for review',
  'skills.manager.review.description':
    'Skill {name} will become public and enter admin review. Other users will see it after approval; until then only you can see it, so please do not submit again.',
} as const
