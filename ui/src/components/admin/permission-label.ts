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

import type { MessageKey } from '@/i18n/types'

/**
 * 内置权限码 → 文案键
 *
 * 后端只用英文种子描述权限码（`permissions.name/description`），界面按当前语言渲染；
 * 这里保持显式映射，避免用模板字符串拼 i18n 键。未登记的权限码回退后端文案。
 */
export const PERMISSION_TEXT_KEYS: Readonly<
  Record<string, readonly [MessageKey, MessageKey]>
> = {
  'org.read': [
    'admin.identity.permissions.item.org.read.name',
    'admin.identity.permissions.item.org.read.description',
  ],
  'org.write': [
    'admin.identity.permissions.item.org.write.name',
    'admin.identity.permissions.item.org.write.description',
  ],
  'org.member.invite': [
    'admin.identity.permissions.item.org.member.invite.name',
    'admin.identity.permissions.item.org.member.invite.description',
  ],
  'org.member.remove': [
    'admin.identity.permissions.item.org.member.remove.name',
    'admin.identity.permissions.item.org.member.remove.description',
  ],
  'org.role.manage': [
    'admin.identity.permissions.item.org.role.manage.name',
    'admin.identity.permissions.item.org.role.manage.description',
  ],
  'org.plan.manage': [
    'admin.identity.permissions.item.org.plan.manage.name',
    'admin.identity.permissions.item.org.plan.manage.description',
  ],
  'asset.bot.read': [
    'admin.identity.permissions.item.asset.bot.read.name',
    'admin.identity.permissions.item.asset.bot.read.description',
  ],
  'asset.bot.write': [
    'admin.identity.permissions.item.asset.bot.write.name',
    'admin.identity.permissions.item.asset.bot.write.description',
  ],
  'asset.mcp.read': [
    'admin.identity.permissions.item.asset.mcp.read.name',
    'admin.identity.permissions.item.asset.mcp.read.description',
  ],
  'asset.mcp.write': [
    'admin.identity.permissions.item.asset.mcp.write.name',
    'admin.identity.permissions.item.asset.mcp.write.description',
  ],
  'asset.a2a.read': [
    'admin.identity.permissions.item.asset.a2a.read.name',
    'admin.identity.permissions.item.asset.a2a.read.description',
  ],
  'asset.a2a.write': [
    'admin.identity.permissions.item.asset.a2a.write.name',
    'admin.identity.permissions.item.asset.a2a.write.description',
  ],
  'asset.skill.read': [
    'admin.identity.permissions.item.asset.skill.read.name',
    'admin.identity.permissions.item.asset.skill.read.description',
  ],
  'asset.skill.write': [
    'admin.identity.permissions.item.asset.skill.write.name',
    'admin.identity.permissions.item.asset.skill.write.description',
  ],
  'asset.task.read': [
    'admin.identity.permissions.item.asset.task.read.name',
    'admin.identity.permissions.item.asset.task.read.description',
  ],
  'asset.task.write': [
    'admin.identity.permissions.item.asset.task.write.name',
    'admin.identity.permissions.item.asset.task.write.description',
  ],
  'asset.task.overview.read': [
    'admin.identity.permissions.item.asset.task.overview.read.name',
    'admin.identity.permissions.item.asset.task.overview.read.description',
  ],
  'asset.automation.read': [
    'admin.identity.permissions.item.asset.automation.read.name',
    'admin.identity.permissions.item.asset.automation.read.description',
  ],
  'asset.automation.write': [
    'admin.identity.permissions.item.asset.automation.write.name',
    'admin.identity.permissions.item.asset.automation.write.description',
  ],
  'asset.library.knowledge.read': [
    'admin.identity.permissions.item.asset.library.knowledge.read.name',
    'admin.identity.permissions.item.asset.library.knowledge.read.description',
  ],
  'asset.library.knowledge.write': [
    'admin.identity.permissions.item.asset.library.knowledge.write.name',
    'admin.identity.permissions.item.asset.library.knowledge.write.description',
  ],
  'asset.library.drive.read': [
    'admin.identity.permissions.item.asset.library.drive.read.name',
    'admin.identity.permissions.item.asset.library.drive.read.description',
  ],
  'asset.library.drive.write': [
    'admin.identity.permissions.item.asset.library.drive.write.name',
    'admin.identity.permissions.item.asset.library.drive.write.description',
  ],
  'admin.users.read': [
    'admin.identity.permissions.item.admin.users.read.name',
    'admin.identity.permissions.item.admin.users.read.description',
  ],
  'admin.users.write': [
    'admin.identity.permissions.item.admin.users.write.name',
    'admin.identity.permissions.item.admin.users.write.description',
  ],
  'admin.roles.read': [
    'admin.identity.permissions.item.admin.roles.read.name',
    'admin.identity.permissions.item.admin.roles.read.description',
  ],
  'admin.roles.write': [
    'admin.identity.permissions.item.admin.roles.write.name',
    'admin.identity.permissions.item.admin.roles.write.description',
  ],
  'admin.permissions.read': [
    'admin.identity.permissions.item.admin.permissions.read.name',
    'admin.identity.permissions.item.admin.permissions.read.description',
  ],
  'admin.permissions.org.read': [
    'admin.identity.permissions.item.admin.permissions.org.read.name',
    'admin.identity.permissions.item.admin.permissions.org.read.description',
  ],
  'admin.drive.read': [
    'admin.identity.permissions.item.admin.drive.read.name',
    'admin.identity.permissions.item.admin.drive.read.description',
  ],
  'admin.drive.write': [
    'admin.identity.permissions.item.admin.drive.write.name',
    'admin.identity.permissions.item.admin.drive.write.description',
  ],
  'admin.audit.read': [
    'admin.identity.permissions.item.admin.audit.read.name',
    'admin.identity.permissions.item.admin.audit.read.description',
  ],
  'org.audit.read': [
    'admin.identity.permissions.item.org.audit.read.name',
    'admin.identity.permissions.item.org.audit.read.description',
  ],
  'org.user.read': [
    'admin.identity.permissions.item.org.user.read.name',
    'admin.identity.permissions.item.org.user.read.description',
  ],
  'org.user.write': [
    'admin.identity.permissions.item.org.user.write.name',
    'admin.identity.permissions.item.org.user.write.description',
  ],
  'admin.settings.read': [
    'admin.identity.permissions.item.admin.settings.read.name',
    'admin.identity.permissions.item.admin.settings.read.description',
  ],
  'admin.settings.write': [
    'admin.identity.permissions.item.admin.settings.write.name',
    'admin.identity.permissions.item.admin.settings.write.description',
  ],
  'admin.model.read': [
    'admin.identity.permissions.item.admin.model.read.name',
    'admin.identity.permissions.item.admin.model.read.description',
  ],
  'admin.model.write': [
    'admin.identity.permissions.item.admin.model.write.name',
    'admin.identity.permissions.item.admin.model.write.description',
  ],
  'admin.releases.read': [
    'admin.identity.permissions.item.admin.releases.read.name',
    'admin.identity.permissions.item.admin.releases.read.description',
  ],
  'admin.releases.write': [
    'admin.identity.permissions.item.admin.releases.write.name',
    'admin.identity.permissions.item.admin.releases.write.description',
  ],
  'admin.organizations.read': [
    'admin.identity.permissions.item.admin.organizations.read.name',
    'admin.identity.permissions.item.admin.organizations.read.description',
  ],
  'admin.skill.read': [
    'admin.identity.permissions.item.admin.skill.read.name',
    'admin.identity.permissions.item.admin.skill.read.description',
  ],
  'admin.skill.write': [
    'admin.identity.permissions.item.admin.skill.write.name',
    'admin.identity.permissions.item.admin.skill.write.description',
  ],
  'admin.bot.read': [
    'admin.identity.permissions.item.admin.bot.read.name',
    'admin.identity.permissions.item.admin.bot.read.description',
  ],
  'admin.bot.write': [
    'admin.identity.permissions.item.admin.bot.write.name',
    'admin.identity.permissions.item.admin.bot.write.description',
  ],
  'admin.mcp.read': [
    'admin.identity.permissions.item.admin.mcp.read.name',
    'admin.identity.permissions.item.admin.mcp.read.description',
  ],
  'admin.mcp.write': [
    'admin.identity.permissions.item.admin.mcp.write.name',
    'admin.identity.permissions.item.admin.mcp.write.description',
  ],
  'admin.a2a.read': [
    'admin.identity.permissions.item.admin.a2a.read.name',
    'admin.identity.permissions.item.admin.a2a.read.description',
  ],
  'admin.a2a.write': [
    'admin.identity.permissions.item.admin.a2a.write.name',
    'admin.identity.permissions.item.admin.a2a.write.description',
  ],
  'admin.server.overview.read': [
    'admin.identity.permissions.item.admin.server.overview.read.name',
    'admin.identity.permissions.item.admin.server.overview.read.description',
  ],
  'admin.tools.read': [
    'admin.identity.permissions.item.admin.tools.read.name',
    'admin.identity.permissions.item.admin.tools.read.description',
  ],
  'admin.content.governance.read': [
    'admin.identity.permissions.item.admin.content.governance.read.name',
    'admin.identity.permissions.item.admin.content.governance.read.description',
  ],
  'admin.content.governance.write': [
    'admin.identity.permissions.item.admin.content.governance.write.name',
    'admin.identity.permissions.item.admin.content.governance.write.description',
  ],
  'admin.content.review.read': [
    'admin.identity.permissions.item.admin.content.review.read.name',
    'admin.identity.permissions.item.admin.content.review.read.description',
  ],
  'admin.content.review.write': [
    'admin.identity.permissions.item.admin.content.review.write.name',
    'admin.identity.permissions.item.admin.content.review.write.description',
  ],
  'admin.asset.overview.read': [
    'admin.identity.permissions.item.admin.asset.overview.read.name',
    'admin.identity.permissions.item.admin.asset.overview.read.description',
  ],
  'admin.asset.orphans.read': [
    'admin.identity.permissions.item.admin.asset.orphans.read.name',
    'admin.identity.permissions.item.admin.asset.orphans.read.description',
  ],
  'admin.asset.orphans.write': [
    'admin.identity.permissions.item.admin.asset.orphans.write.name',
    'admin.identity.permissions.item.admin.asset.orphans.write.description',
  ],
  'billing.plan.manage': [
    'admin.identity.permissions.item.billing.plan.manage.name',
    'admin.identity.permissions.item.billing.plan.manage.description',
  ],
  'page.admin.users': [
    'admin.identity.permissions.item.page.admin.users.name',
    'admin.identity.permissions.item.page.admin.users.description',
  ],
  'page.admin.roles': [
    'admin.identity.permissions.item.page.admin.roles.name',
    'admin.identity.permissions.item.page.admin.roles.description',
  ],
  'page.admin.permissions': [
    'admin.identity.permissions.item.page.admin.permissions.name',
    'admin.identity.permissions.item.page.admin.permissions.description',
  ],
  'page.admin.organizations': [
    'admin.identity.permissions.item.page.admin.organizations.name',
    'admin.identity.permissions.item.page.admin.organizations.description',
  ],
  'page.admin.assets': [
    'admin.identity.permissions.item.page.admin.assets.name',
    'admin.identity.permissions.item.page.admin.assets.description',
  ],
  'page.admin.services': [
    'admin.identity.permissions.item.page.admin.services.name',
    'admin.identity.permissions.item.page.admin.services.description',
  ],
  'page.admin.skills': [
    'admin.identity.permissions.item.page.admin.skills.name',
    'admin.identity.permissions.item.page.admin.skills.description',
  ],
  'page.admin.bots': [
    'admin.identity.permissions.item.page.admin.bots.name',
    'admin.identity.permissions.item.page.admin.bots.description',
  ],
  'page.admin.model': [
    'admin.identity.permissions.item.page.admin.model.name',
    'admin.identity.permissions.item.page.admin.model.description',
  ],
  'page.admin.toolpacks': [
    'admin.identity.permissions.item.page.admin.toolpacks.name',
    'admin.identity.permissions.item.page.admin.toolpacks.description',
  ],
  'page.admin.content': [
    'admin.identity.permissions.item.page.admin.content.name',
    'admin.identity.permissions.item.page.admin.content.description',
  ],
  'page.admin.reviews': [
    'admin.identity.permissions.item.page.admin.reviews.name',
    'admin.identity.permissions.item.page.admin.reviews.description',
  ],
  'page.admin.releases': [
    'admin.identity.permissions.item.page.admin.releases.name',
    'admin.identity.permissions.item.page.admin.releases.description',
  ],
  'page.admin.orphans': [
    'admin.identity.permissions.item.page.admin.orphans.name',
    'admin.identity.permissions.item.page.admin.orphans.description',
  ],
  'page.admin.drivequota': [
    'admin.identity.permissions.item.page.admin.drivequota.name',
    'admin.identity.permissions.item.page.admin.drivequota.description',
  ],
  'page.admin.config': [
    'admin.identity.permissions.item.page.admin.config.name',
    'admin.identity.permissions.item.page.admin.config.description',
  ],
  'page.organization.overview': [
    'admin.identity.permissions.item.page.organization.overview.name',
    'admin.identity.permissions.item.page.organization.overview.description',
  ],
  'page.organization.members': [
    'admin.identity.permissions.item.page.organization.members.name',
    'admin.identity.permissions.item.page.organization.members.description',
  ],
  'page.organization.roles': [
    'admin.identity.permissions.item.page.organization.roles.name',
    'admin.identity.permissions.item.page.organization.roles.description',
  ],
  'page.organization.permissions': [
    'admin.identity.permissions.item.page.organization.permissions.name',
    'admin.identity.permissions.item.page.organization.permissions.description',
  ],
  'page.organization.audit': [
    'admin.identity.permissions.item.page.organization.audit.name',
    'admin.identity.permissions.item.page.organization.audit.description',
  ],
}

/**
 * 读取权限码的本地化名称与说明
 *
 * Args:
 *   translate: 文案取值函数
 *   permission: 后端返回的权限项（含英文种子名称与说明）
 *
 * Returns:
 *   当前语言下的名称与说明；未登记时回退后端文案
 */
export function permissionText(
  translate: (key: MessageKey) => string,
  permission: { code: string; name: string; description: string },
): { name: string; description: string } {
  const keys = PERMISSION_TEXT_KEYS[permission.code]
  if (!keys) return { name: permission.name, description: permission.description }
  return { name: translate(keys[0]), description: translate(keys[1]) }
}
