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
 * 管理端：MCP / A2A / 服务与工具包
 */
export const adminIntegrations = {
  'admin.integrations.common.refresh': 'Refresh',
  'admin.integrations.common.actionFailed': 'Operation failed',
  'admin.integrations.common.deleteSuccess': 'Deleted successfully',
  'admin.integrations.common.deleteFailed': 'Delete failed',
  'admin.integrations.common.deleting': 'Deleting...',
  'admin.integrations.common.saving': 'Saving...',
  'admin.integrations.common.updateSuccess': 'Updated successfully',
  'admin.integrations.common.createSuccess': 'Created successfully',
  'admin.integrations.common.toastEnabled': 'Enabled "{name}"',
  'admin.integrations.common.toastDisabled': 'Disabled "{name}"',
  'admin.integrations.common.addService': 'Add service',
  'admin.integrations.common.categoryLabel': 'Type',
  'admin.integrations.common.categorySystemOption': 'System (public)',
  'admin.integrations.common.categoryPlatformOption': 'Platform (access-controlled)',
  'admin.integrations.common.platformNameLabel': 'Platform name',
  'admin.integrations.common.platformNamePlaceholder': 'Enter the platform name',
  'admin.integrations.common.enabledLabel': 'Enabled',
  'admin.integrations.common.platformLabel': 'Platform: {name}',
  'admin.integrations.common.systemBadge': 'System',
  'admin.integrations.common.platformBadge': 'Platform',
  'admin.integrations.common.disabledBadge': 'Disabled',

  'admin.integrations.tabs.ariaLabel': 'Service management categories',
  'admin.integrations.services.noPermission': 'You do not have permission to view any service management module.',
  'admin.integrations.mcp.readonlyHint': 'Read-only: you can view MCP services but cannot edit them.',
  'admin.integrations.a2a.readonlyHint': 'Read-only: you can view A2A services but cannot edit them.',
  'admin.integrations.toolPacks.noReadPermission': 'You do not have permission to view tool packs.',
  'admin.integrations.tabs.mcpLabel': 'MCP management',
  'admin.integrations.tabs.mcpHint':
    'Onboarding, enablement, and health of platform-level MCP services',
  'admin.integrations.tabs.a2aLabel': 'A2A management',
  'admin.integrations.tabs.a2aHint':
    'Agent cards and authentication settings for platform-level A2A services',
  'admin.integrations.tabs.usageLabel': 'Service usage',
  'admin.integrations.tabs.usageHint': 'Calls and enablement of user-built MCP/A2A services',

  'admin.integrations.mcp.toastToolsFailed': 'Failed to load the tool list',
  'admin.integrations.mcp.toastCategorySystem': 'Set "{name}" as a system MCP',
  'admin.integrations.mcp.toastCategoryPlatform': 'Set "{name}" as a platform MCP',
  'admin.integrations.mcp.toolsNoticeFallback':
    'The service returned no available tools; showing configured entries only',
  'admin.integrations.mcp.searchPlaceholder': 'Search service name/platform/tool...',
  'admin.integrations.mcp.count': '{count} MCP services',
  'admin.integrations.mcp.countFiltered': '{count} MCP services (filtered from {total})',
  'admin.integrations.mcp.emptySearch': 'No matching MCP services',
  'admin.integrations.mcp.empty': 'No MCP services yet',
  'admin.integrations.mcp.viewTools': 'View tools',
  'admin.integrations.mcp.noTools': 'No tools available',
  'admin.integrations.mcp.menuEdit': 'Edit configuration',
  'admin.integrations.mcp.menuSetPlatform': 'Set as platform MCP',
  'admin.integrations.mcp.menuSetSystem': 'Set as system MCP',
  'admin.integrations.mcp.deleteConfirm':
    'Delete MCP service "{name}"? This action cannot be undone.',
  'admin.integrations.mcp.status.ok': 'The service returned no available tools',
  'admin.integrations.mcp.status.timeout': 'Connection timed out. Try again later',
  'admin.integrations.mcp.status.error': 'Connection failed. Check the service status',
  'admin.integrations.mcp.status.authRequired':
    'Configure a personal MCP key before loading the tool list',
  'admin.integrations.mcp.status.unreachable':
    'Service unreachable. Check the network or service status',
  'admin.integrations.mcp.status.handshakeFailed':
    'MCP handshake failed (service reachable but protocol interaction is abnormal). Contact the service provider',
  'admin.integrations.mcp.status.zeroTools':
    'Service connected but registered no tools. Contact the service provider to confirm tool registration',
  'admin.integrations.mcp.whitelist.cacheableLabel': 'Cacheable tools whitelist',
  'admin.integrations.mcp.whitelist.cacheableDescription':
    'Result cache whitelist for idempotent read tools (list/detail/search); caching is off by default',
  'admin.integrations.mcp.whitelist.idempotentLabel': 'Idempotent dedup whitelist',
  'admin.integrations.mcp.whitelist.idempotentDescription':
    'Dedup whitelist for calls with the same parameters within a session (e.g. export/submit task-launching tools)',
  'admin.integrations.mcp.whitelist.selected': 'Selected {selected} / {total}',
  'admin.integrations.mcp.whitelist.configured': 'Configured {count}',
  'admin.integrations.mcp.whitelist.loading': 'Loading tools...',
  'admin.integrations.mcp.whitelist.empty': 'No tools',
  'admin.integrations.mcp.whitelist.recommended': 'Recommended',
  'admin.integrations.mcp.whitelist.polling': 'Polling · do not cache',
  'admin.integrations.mcp.whitelist.detailAria': 'View details for {name}',
  'admin.integrations.mcp.form.nameRequired': 'Enter the service name',
  'admin.integrations.mcp.form.nameInvalid':
    'The service name may contain only letters, numbers, hyphens, and underscores (e.g. qqmap); put any Chinese name in the description',
  'admin.integrations.mcp.form.urlRequired': 'Enter the service URL',
  'admin.integrations.mcp.form.platformNameRequired':
    'A platform name is required for platform MCPs',
  'admin.integrations.mcp.form.timeoutInvalid':
    'Invocation timeout must be an integer from 1 to 3600 seconds',
  'admin.integrations.mcp.form.concurrencyInvalid':
    'Concurrency limit must be an integer from 1 to 64',
  'admin.integrations.mcp.editTitle': 'Edit MCP service',
  'admin.integrations.mcp.createTitle': 'Add MCP service',
  'admin.integrations.mcp.dialogDescription':
    'Configure MCP service connection details and permission category',
  'admin.integrations.mcp.form.nameLabel': 'Service name',
  'admin.integrations.mcp.form.namePlaceholder': 'e.g. my-server',
  'admin.integrations.mcp.form.urlLabel': 'Service URL',
  'admin.integrations.mcp.form.urlPlaceholder':
    'https://example.com/mcp or https://example.com/sse?key=xxx',
  'admin.integrations.mcp.form.transportLabel': 'Transport',
  'admin.integrations.mcp.form.transportSseHint': 'Use the SSE transport for /sse endpoints',
  'admin.integrations.mcp.form.transportHttpHint':
    '/mcp endpoints usually use the Streamable HTTP transport',
  'admin.integrations.mcp.form.descriptionLabel': 'Description',
  'admin.integrations.mcp.form.descriptionPlaceholder': 'What the service is for',
  'admin.integrations.mcp.form.timeoutLabel': 'Invocation timeout (s)',
  'admin.integrations.mcp.form.timeoutPlaceholder': 'Blank = platform default (120)',
  'admin.integrations.mcp.form.concurrencyLabel': 'Concurrency limit',
  'admin.integrations.mcp.form.concurrencyPlaceholder': 'Blank = platform default (4)',
  'admin.integrations.mcp.form.stabilityHint':
    'Invocation stability settings: the timeout caps a single tool invocation (it switches to an async task on timeout), and the concurrency limit is the per-service backpressure semaphore. Leave blank to use platform defaults.',

  'admin.integrations.a2a.toastCategorySystem': 'Set "{name}" as a system A2A service',
  'admin.integrations.a2a.toastCategoryPlatform': 'Set "{name}" as a platform A2A service',
  'admin.integrations.a2a.searchPlaceholder': 'Search name/service ID/URL...',
  'admin.integrations.a2a.count': '{count} A2A services',
  'admin.integrations.a2a.countFiltered': '{count} A2A services (filtered from {total})',
  'admin.integrations.a2a.emptySearch': 'No matching A2A services',
  'admin.integrations.a2a.empty': 'No A2A services yet',
  'admin.integrations.a2a.menuEdit': 'Edit configuration',
  'admin.integrations.a2a.menuSetPlatform': 'Set as platform A2A',
  'admin.integrations.a2a.menuSetSystem': 'Set as system A2A',
  'admin.integrations.a2a.deleteConfirm':
    'Delete A2A service "{name}"? This action cannot be undone.',
  'admin.integrations.a2a.authConfigured': 'Authenticated',
  'admin.integrations.a2a.authNotConfigured': 'Not authenticated · delegation disabled',
  'admin.integrations.a2a.authSchemeNone': 'None (delegation disabled)',
  'admin.integrations.a2a.authSchemeBearerToken': 'Bearer Token',
  'admin.integrations.a2a.authSchemeApiKey': 'API Key',
  'admin.integrations.a2a.authSchemeStaticHeaders': 'Custom headers',
  'admin.integrations.a2a.editTitle': 'Edit A2A service',
  'admin.integrations.a2a.createTitle': 'Add A2A service',
  'admin.integrations.a2a.dialogDescription':
    'Configure A2A service connection details and permission category',
  'admin.integrations.a2a.form.urlRequired': 'Enter the Base URL',
  'admin.integrations.a2a.form.platformNameRequired':
    'A platform name is required for platform A2A services',
  'admin.integrations.a2a.form.bearerTokenRequired':
    'The bearer_token scheme requires a token',
  'admin.integrations.a2a.form.apiKeyRequired': 'The api_key scheme requires an API key',
  'admin.integrations.a2a.form.headersNotObject': 'headers must be a JSON object',
  'admin.integrations.a2a.form.headersEmpty':
    'The static_headers scheme requires at least one header',
  'admin.integrations.a2a.form.headersInvalidJson': 'Invalid header JSON: {message}',
  'admin.integrations.a2a.form.headersInvalidJsonBare': 'Invalid header JSON',
  'admin.integrations.a2a.form.outboundAuthLabel': 'Outbound authentication',
  'admin.integrations.a2a.form.authConfiguredHint':
    'Currently configured (credentials are not shown)',
  'admin.integrations.a2a.form.authNotConfiguredHint': 'Not configured',
  'admin.integrations.a2a.form.authHint':
    'A2A services without authentication are blocked from delegation by the security policy',
  'admin.integrations.a2a.form.credentialKeepPlaceholder':
    'Configured; leave blank to keep unchanged',
  'admin.integrations.a2a.form.tokenHeaderPlaceholder':
    'Token header name (optional, defaults to X-API-Key)',

  'admin.integrations.health.state.ok': 'Healthy',
  'admin.integrations.health.state.degraded': 'Degraded',
  'admin.integrations.health.state.unreachable': 'Unreachable',
  'admin.integrations.health.state.circuitOpen': 'Circuit open',
  'admin.integrations.health.state.unknown': 'No data',
  'admin.integrations.health.failure.timeout': 'Invocation timed out',
  'admin.integrations.health.failure.error': 'Invocation error',
  'admin.integrations.health.failure.authExpired': 'Credentials expired',
  'admin.integrations.health.failure.busy': 'Concurrency queue timed out',
  'admin.integrations.health.failure.circuitOpen': 'Circuit-open fast failure',
  'admin.integrations.health.loadFailed': 'Failed to load the health snapshot',
  'admin.integrations.health.title': 'Service health and latency',
  'admin.integrations.health.scope':
    'Replica-local scope{replica}; see Prometheus for cross-replica aggregates',
  'admin.integrations.health.loading': 'Loading collected data...',
  'admin.integrations.health.empty':
    'No data collected yet (this replica has no MCP calls or the connection pool is not enabled)',
  'admin.integrations.health.table.service': 'Service',
  'admin.integrations.health.table.state': 'Status',
  'admin.integrations.health.table.successRate': 'Success rate',
  'admin.integrations.health.table.latency': 'Avg / p95 / Max',
  'admin.integrations.health.table.calls': 'Calls (failed)',
  'admin.integrations.health.table.toolsAndConcurrency': 'Tools / concurrency limit',
  'admin.integrations.health.table.lastFailure': 'Last failure',
  'admin.integrations.health.defaultConcurrency': 'default',
  'admin.integrations.health.noErrorSummary': 'No error summary',

  'admin.integrations.toolPacks.effect.read': 'Read-only',
  'admin.integrations.toolPacks.effect.write': 'Standard write',
  'admin.integrations.toolPacks.effect.dangerous': 'High risk',
  'admin.integrations.toolPacks.env.local': 'User device',
  'admin.integrations.toolPacks.env.cloud': 'Cloud sandbox',
  'admin.integrations.toolPacks.env.both': 'Cross-environment',
  'admin.integrations.toolPacks.optionalBadge': 'Injected on demand',
  'admin.integrations.toolPacks.dynamicBadge': 'Dynamic manifest',
  'admin.integrations.toolPacks.declaredLabel': 'Declared',
  'admin.integrations.toolPacks.declaredWarning':
    'Declaration mismatch: {tools} are graded higher than declared (approval uses per-tool grading)',
  'admin.integrations.toolPacks.warningSeparator': ', ',
  'admin.integrations.toolPacks.dynamicManifestHint':
    'The tool list is discovered at runtime from configured MCP servers and changes with configuration; see the tools of each service under MCP management.',
  'admin.integrations.toolPacks.toolsSummary': 'Tool list ({count} items)',
  'admin.integrations.toolPacks.expandHint': '· Click to expand',
  'admin.integrations.toolPacks.headerDescription':
    'Registry-layer metadata of built-in tool packs (protocols unchanged); the list is derived statically with no drift',
  'admin.integrations.toolPacks.loadingStatusTitle': 'Tool loading',
  'admin.integrations.toolPacks.loadedSummary':
    '{tools} tools loaded · {packs} tool packs',
  'admin.integrations.toolPacks.sourceRuntime': '(last real assembly on this replica)',
  'admin.integrations.toolPacks.sourceConfig':
    '(derived from configuration; no task has run yet)',
  'admin.integrations.toolPacks.degraded': 'Degraded: {reason}',
  'admin.integrations.toolPacks.groupSwitchHint':
    'Group switching: set tool_loading.mode=group plus groups in config.yaml, or the TOOL_LOADING_MODE/TOOL_LOADING_GROUPS environment variables, then restart. Defaults to full (same as before); if filtering yields nothing it falls back to full and shows the degradation reason here.',
  'admin.integrations.toolPacks.loading': 'Loading…',
  'admin.integrations.toolPacks.empty':
    'No tool pack descriptors yet (the registry layer produced no tool packs)',
  'admin.integrations.toolPacks.coreSection':
    'Core assembly ({count} packs · injected into every session)',
  'admin.integrations.toolPacks.optionalSection':
    'Injected on demand ({count} packs · conditionally registered)',
  'admin.integrations.toolPacks.loadFailed': 'Failed to load the tool pack list',
} as const
