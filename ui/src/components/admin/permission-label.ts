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
  'asset.bot.publish': [
    'admin.identity.permissions.item.asset.bot.publish.name',
    'admin.identity.permissions.item.asset.bot.publish.description',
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
  'library.read': [
    'admin.identity.permissions.item.library.read.name',
    'admin.identity.permissions.item.library.read.description',
  ],
  'library.write': [
    'admin.identity.permissions.item.library.write.name',
    'admin.identity.permissions.item.library.write.description',
  ],
  'library.share': [
    'admin.identity.permissions.item.library.share.name',
    'admin.identity.permissions.item.library.share.description',
  ],
  'session.create': [
    'admin.identity.permissions.item.session.create.name',
    'admin.identity.permissions.item.session.create.description',
  ],
  'session.manage': [
    'admin.identity.permissions.item.session.manage.name',
    'admin.identity.permissions.item.session.manage.description',
  ],
  'admin.users.read': [
    'admin.identity.permissions.item.admin.users.read.name',
    'admin.identity.permissions.item.admin.users.read.description',
  ],
  'admin.users.write': [
    'admin.identity.permissions.item.admin.users.write.name',
    'admin.identity.permissions.item.admin.users.write.description',
  ],
  'admin.settings.read': [
    'admin.identity.permissions.item.admin.settings.read.name',
    'admin.identity.permissions.item.admin.settings.read.description',
  ],
  'admin.settings.write': [
    'admin.identity.permissions.item.admin.settings.write.name',
    'admin.identity.permissions.item.admin.settings.write.description',
  ],
  'admin.content.write': [
    'admin.identity.permissions.item.admin.content.write.name',
    'admin.identity.permissions.item.admin.content.write.description',
  ],
  'billing.plan.manage': [
    'admin.identity.permissions.item.billing.plan.manage.name',
    'admin.identity.permissions.item.billing.plan.manage.description',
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
