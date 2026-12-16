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
 * 我的服务(MCP/A2A 接入)文案(zh-CN 译文)
 */
export const services = {
  'services.list.title': '我的服务',
  'services.list.subtitle': '自助接入你自己的 MCP / A2A 服务,仅本人可见可用',
  'services.list.searchPlaceholder': '搜索名称/地址',
  'services.list.create': '新增{name}',
  'services.list.tabMcp': 'MCP 服务 ({count})',
  'services.list.tabA2a': 'A2A 服务 ({count})',
  'services.list.emptyMcp': '还没有自建MCP服务,点击右上角新增',
  'services.list.emptyA2a': '还没有自建A2A服务,点击右上角新增(必须配置出站鉴权)',
  'services.list.enabled': '启用',
  'services.list.disabled': '停用',
  'services.list.noDescription': '无描述',
  'services.list.mcpMeta': '{transport} · 凭证{status}',
  'services.list.credentials': '凭证{status}',
  'services.list.authConfigured': '已配置',
  'services.list.authNotConfigured': '未配置',
  'services.list.toastEnabled': '已启用「{name}」',
  'services.list.toastDisabled': '已禁用「{name}」',
  'services.list.loadFailed': '加载我的服务失败',
  'services.list.actionFailed': '操作失败',
  'services.list.updateFailed': '更新失败',
  'services.list.createFailed': '创建失败',
  'services.list.deleteFailed': '删除失败',
  'services.form.urlLabel': '服务URL',
  'services.form.authLabel': '鉴权方式',
  'services.form.headersLabel': '请求头(每行 Key: Value)',
  'services.form.credentialLabel': '凭证',
  'services.form.saving': '保存中...',
  'services.mcp.createTitle': '新增MCP服务',
  'services.mcp.editTitle': '编辑MCP服务',
  'services.mcp.description':
    '仅支持 streamable_http/sse,凭证仅显示脱敏值;平台级凭证请管理员配置。',
  'services.mcp.nameLabel': '服务名',
  'services.mcp.namePlaceholder': '字母/数字/中划线/下划线,全局唯一',
  'services.mcp.urlPlaceholder': 'https://example.com/mcp',
  'services.mcp.descriptionLabel': '描述',
  'services.mcp.transportLabel': '传输方式',
  'services.mcp.headersPlaceholder': 'Authorization: Bearer ****\nX-Api-Key: ****',
  'services.mcp.updated': 'MCP服务已更新',
  'services.mcp.created': 'MCP服务已创建',
  'services.mcp.deleted': 'MCP服务已删除',
  'services.mcp.deleteConfirm': '确认删除MCP服务「{name}」?删除后该服务将不再对你会话可用。',
  'services.a2a.createTitle': '新增A2A服务',
  'services.a2a.editTitle': '编辑A2A服务',
  'services.a2a.description': '出于安全要求,自建A2A必须配置出站鉴权,禁止匿名委派。',
  'services.a2a.urlPlaceholder': 'https://example.com',
  'services.a2a.tokenHeaderLabel': '令牌头名(默认 X-API-Key)',
  'services.a2a.credentialPlaceholder': '留空或提交脱敏值将保持原凭证',
  'services.a2a.updated': 'A2A服务已更新',
  'services.a2a.created': 'A2A服务已创建',
  'services.a2a.deleted': 'A2A服务已删除',
  'services.a2a.deleteConfirm': '确认删除A2A服务「{name}」?',
} as const
