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
 * 我的记忆文案
 */
export const memory = {
  'memory.title': 'My memory',
  'memory.description':
    'Remembers your preferences and facts across sessions: injected automatically when a session starts, and the agent can save or retrieve memories at any time during a conversation.',
  'memory.contentPlaceholder':
    'One sentence, e.g. Prefers concise replies in Chinese; reports delivered in Markdown first',
  'memory.saving': 'Saving...',
  'memory.submit': 'Save memory',
  'memory.loading': 'Loading...',
  'memory.empty':
    'No memories yet. Ask the agent to remember your preferences in a conversation, or add one with the form above.',
  'memory.emptyFiltered': 'No memories under the current filter.',
  'memory.projectFilter.label': 'Filter by project',
  'memory.projectFilter.all': 'All',
  'memory.projectFilter.shared': 'Shared',
  'memory.projectTag': 'Project: {name}',
  'memory.source.session': 'Saved from conversation',
  'memory.source.manual': 'Added manually',
  'memory.delete.description': 'Delete this memory? New sessions will no longer inject it.',
  'memory.category.preference': 'Preference',
  'memory.category.preferenceDesc': 'Expression, process, and tooling habits',
  'memory.category.fact': 'Fact',
  'memory.category.factDesc': 'Identity, environment, and stable constraints',
  'memory.category.project': 'Project',
  'memory.category.projectDesc': 'Key background of long-term projects',
  'memory.toast.loadFailed': 'Failed to load memories',
  'memory.toast.contentRequired': 'Memory content cannot be empty',
  'memory.toast.created': 'Memory saved',
  'memory.toast.saveFailed': 'Failed to save memory',
  'memory.toast.deleted': 'Memory deleted',
  'memory.toast.deleteFailed': 'Failed to delete memory',
} as const
