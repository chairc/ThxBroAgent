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
 * 我的服务(MCP/A2A 接入)文案
 */
export const services = {
  'services.list.title': 'My Services',
  'services.list.subtitle':
    'Connect your own MCP / A2A services. Visible and usable only by you.',
  'services.list.searchPlaceholder': 'Search name/address',
  'services.list.create': 'Add {name}',
  'services.list.tabMcp': 'MCP services ({count})',
  'services.list.tabA2a': 'A2A services ({count})',
  'services.list.emptyMcp': 'No self-built MCP services yet. Click Add in the top right corner.',
  'services.list.emptyA2a':
    'No self-built A2A services yet. Click Add in the top right corner (outbound authentication is required).',
  'services.list.enabled': 'Enabled',
  'services.list.disabled': 'Disabled',
  'services.list.noDescription': 'No description',
  'services.list.mcpMeta': '{transport} · Credentials {status}',
  'services.list.credentials': 'Credentials {status}',
  'services.list.authConfigured': 'configured',
  'services.list.authNotConfigured': 'not configured',
  'services.list.toastEnabled': 'Enabled "{name}"',
  'services.list.toastDisabled': 'Disabled "{name}"',
  'services.list.loadFailed': 'Failed to load services',
  'services.list.actionFailed': 'Operation failed',
  'services.list.updateFailed': 'Update failed',
  'services.list.createFailed': 'Create failed',
  'services.list.deleteFailed': 'Delete failed',
  'services.form.urlLabel': 'Service URL',
  'services.form.authLabel': 'Authentication',
  'services.form.headersLabel': 'Headers (one Key: Value per line)',
  'services.form.credentialLabel': 'Credential',
  'services.form.saving': 'Saving...',
  'services.mcp.createTitle': 'Add MCP service',
  'services.mcp.editTitle': 'Edit MCP service',
  'services.mcp.description':
    'Only streamable_http/sse are supported; credentials are shown masked only. Configure platform-level credentials through the administrator.',
  'services.mcp.nameLabel': 'Service name',
  'services.mcp.namePlaceholder': 'Letters/numbers/hyphens/underscores, globally unique',
  'services.mcp.urlPlaceholder': 'https://example.com/mcp',
  'services.mcp.descriptionLabel': 'Description',
  'services.mcp.transportLabel': 'Transport',
  'services.mcp.headersPlaceholder': 'Authorization: Bearer ****\nX-Api-Key: ****',
  'services.mcp.updated': 'MCP service updated',
  'services.mcp.created': 'MCP service created',
  'services.mcp.deleted': 'MCP service deleted',
  'services.mcp.deleteConfirm':
    'Delete MCP service "{name}"? Once deleted, the service will no longer be available to your sessions.',
  'services.a2a.createTitle': 'Add A2A service',
  'services.a2a.editTitle': 'Edit A2A service',
  'services.a2a.description':
    'For security, self-built A2A services must configure outbound authentication; anonymous delegation is not allowed.',
  'services.a2a.urlPlaceholder': 'https://example.com',
  'services.a2a.tokenHeaderLabel': 'Token header name (default X-API-Key)',
  'services.a2a.credentialPlaceholder':
    'Leave blank or submit the masked value to keep the existing credential',
  'services.a2a.updated': 'A2A service updated',
  'services.a2a.created': 'A2A service created',
  'services.a2a.deleted': 'A2A service deleted',
  'services.a2a.deleteConfirm': 'Delete A2A service "{name}"?',
} as const
