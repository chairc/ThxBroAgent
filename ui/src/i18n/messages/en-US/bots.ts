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
 * Bot 群聊与入站协议文案
 */
export const bots = {
  'bots.inbound.title': '{name} · Inbound protocol',
  'bots.inbound.description':
    'External systems call this bot over the A2A protocol. The inbound channel is controlled by the A2A_INBOUND_MODE deployment switch; when it is off, the URLs below all return 404.',
  'bots.inbound.noManageable':
    'You have no manageable bots. Inbound credentials are available only to the bot owner or platform administrators; bots you can use are still available for collaboration in the "Group chat" tab.',
  'bots.inbound.refresh': 'Refresh credentials',
  'bots.inbound.loadFailed': 'Failed to load credentials',
  'bots.inbound.loading': 'Loading credentials...',
  'bots.inbound.loadError': 'Failed to load credentials: {error}',
  'bots.inbound.copied': 'Copied',
  'bots.inbound.copyFailed': 'Copy failed. Please select the text and copy it manually.',
  'bots.inbound.copy': 'Copy',
  'bots.inbound.copyUrl': 'Copy URL',
  'bots.inbound.urlUnavailable': 'URL unavailable',
  'bots.inbound.urlCopied': 'URL copied',
  'bots.inbound.section.endpoints': 'External URLs',
  'bots.inbound.endpoint.send': 'Submit task',
  'bots.inbound.endpoint.poll': 'Poll task',
  'bots.inbound.section.credentials': 'Credential status',
  'bots.inbound.namePlaceholder': 'Credential name (optional)',
  'bots.inbound.issue': 'Issue credential',
  'bots.inbound.issueFailed': 'Failed to issue credential',
  'bots.inbound.issuedOnce': 'Credential issued, shown only once',
  'bots.inbound.secretHint':
    'It cannot be viewed again after this notice is closed; if lost, revoke it and issue a new one.',
  'bots.inbound.empty':
    'No credentials issued yet. After issuing, use key_id.secret as the Bearer token.',
  'bots.inbound.status.active': 'Active',
  'bots.inbound.status.revoked': 'Revoked',
  'bots.inbound.unnamed': 'Unnamed',
  'bots.inbound.lastUsed': 'Last used: {time}',
  'bots.inbound.createdAt': 'Created: {time}',
  'bots.inbound.revoke': 'Revoke',
  'bots.inbound.revoked': 'Credential revoked',
  'bots.inbound.revokeFailed': 'Failed to revoke credential',
  'bots.inbound.tryAgainLater': 'Please try again later.',
  'bots.inbound.section.examples': 'Usage examples',
  'bots.inbound.examplesHint':
    'Examples are generated from the credential type selected above. Bearer: Authorization: Bearer {token}; API Key: X-API-Key: {token}; HMAC: X-A2A-Key-Id / X-A2A-Signature / X-A2A-Timestamp (signature string timestamp.METHOD.path.sha256(body); the key is sha256(secret)).',
  'bots.inbound.pollLabel': 'Poll task:',
  'bots.inbound.exampleMessage': 'Hello',
  'bots.inbound.exampleTaskId': '<task.id returned by message/send>',
  'bots.page.tabAria': 'Bot capabilities',
  'bots.page.tab.group': 'Group chat',
  'bots.page.tab.inbound': 'Inbound protocol',
  'bots.page.refreshing': 'Refreshing',
  'bots.page.refresh': 'Refresh',
  'bots.page.creating': 'Creating...',
  'bots.page.createGroup': 'Create group chat ({count})',
  'bots.page.disabled': 'Bot capabilities are not enabled. Ask an administrator to enable the Bot registry and runtime, then try again.',
  'bots.page.loading': 'Loading...',
  'bots.page.empty': 'No bots available. Create and publish a bot version in Bot management first.',
  'bots.page.tour.title': 'Bot capabilities at a glance',
  'bots.page.tour.body': 'Press Alt+B on any page to return here: select two or more bots to create a group chat; open the "Inbound protocol" tab to see a bot\'s public address, credential status and call examples; "Routines" live under the Routines tab of Automations.',
  'bots.page.tour.dismiss': "Don't show again",
  'bots.page.intro': 'Select two or more available bots to create a group chat; the first selected bot acts as the coordinator and dispatches tasks and aggregates results.',
  'bots.page.groupDisabled': 'Bot group chat is not enabled. Ask an administrator to enable the Bot runtime, then try again.',
  'bots.page.availableCount': 'Available {usable} / {total}',
  'bots.page.noDescription': 'No description',
  'bots.page.badge.available': 'Available',
  'bots.page.badge.unavailable': 'Unavailable',
  'bots.page.badge.coordinator': 'Coordinator',
  'bots.page.toast.loadFailed': 'Failed to load the bot catalog',
  'bots.page.toast.createFailed': 'Failed to create the group chat',
  'bots.page.toast.created': 'Group chat created',
  'bots.page.retryLater': 'Please try again later',
} as const
