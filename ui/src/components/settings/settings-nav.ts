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
 * 设置窗口左栏导航配置与搜索过滤
 *
 * 分组与条目顺序即展示顺序; 未实现的条目用 `comingSoon` 标记,
 * 渲染时置灰并显示「即将上线」徽标, 不参与面板切换。
 */
import {
  Brain,
  Building2,
  CircleHelp,
  Cpu,
  CreditCard,
  Database,
  Keyboard,
  MessagesSquare,
  Palette,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  User,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { MessageKey } from '@/i18n/types'

/** 设置面板标识(右栏按此渲染对应内容) */
export type SettingsSectionId =
  | 'general'
  | 'profile'
  | 'organizations'
  | 'plan'
  | 'appearance'
  | 'shortcuts'
  | 'chatFlow'
  | 'personalization'
  | 'memory'
  | 'customModel'
  | 'dataManagement'
  | 'securityCenter'
  | 'about'

/** 单条设置项 */
export type SettingsNavItem = {
  id: SettingsSectionId
  labelKey: MessageKey
  icon: LucideIcon
  /** 未实现: 置灰 + 「即将上线」徽标, 不可点击 */
  comingSoon?: boolean
}

/** 设置项分组 */
export type SettingsNavGroup = {
  /** 分组标识(仅用于 key, 不渲染) */
  key: string
  titleKey: MessageKey
  items: SettingsNavItem[]
}

/** 默认打开的设置面板 */
export const DEFAULT_SETTINGS_SECTION: SettingsSectionId = 'general'

/** 左栏分组与条目(顺序即展示顺序) */
export const SETTINGS_NAV_GROUPS: readonly SettingsNavGroup[] = [
  {
    key: 'general',
    titleKey: 'settings.group.general',
    items: [
      { id: 'general', labelKey: 'settings.nav.general', icon: SlidersHorizontal },
      { id: 'profile', labelKey: 'settings.nav.profile', icon: User },
      { id: 'organizations', labelKey: 'settings.nav.organizations', icon: Building2 },
      { id: 'plan', labelKey: 'settings.nav.plan', icon: CreditCard, comingSoon: true },
      { id: 'appearance', labelKey: 'settings.nav.appearance', icon: Palette },
      { id: 'shortcuts', labelKey: 'settings.nav.shortcuts', icon: Keyboard },
    ],
  },
  {
    key: 'features',
    titleKey: 'settings.group.features',
    items: [
      { id: 'chatFlow', labelKey: 'settings.nav.chatFlow', icon: MessagesSquare },
      { id: 'personalization', labelKey: 'settings.nav.personalization', icon: Sparkles },
      { id: 'memory', labelKey: 'settings.nav.memory', icon: Brain },
      { id: 'customModel', labelKey: 'settings.nav.customModel', icon: Cpu },
    ],
  },
  {
    key: 'security',
    titleKey: 'settings.group.security',
    items: [
      { id: 'dataManagement', labelKey: 'settings.nav.dataManagement', icon: Database, comingSoon: true },
      { id: 'securityCenter', labelKey: 'settings.nav.securityCenter', icon: ShieldCheck, comingSoon: true },
    ],
  },
  {
    key: 'about',
    titleKey: 'settings.group.about',
    items: [{ id: 'about', labelKey: 'settings.nav.about', icon: CircleHelp }],
  },
]

/**
 * 按关键词过滤左栏导航
 *
 * 匹配范围为当前语言下的条目文案与分组标题(大小写不敏感);
 * 空查询原样返回全部分组, 过滤后无命中的分组整组剔除。
 *
 * Args:
 *   query: 搜索框原始输入
 *   translate: 文案取值函数(组件内传 `t`, 测试可传字典查表)
 *   groups: 待过滤分组, 默认取左栏全量配置
 *
 * Returns:
 *   过滤后的分组列表(不修改原配置)
 */
export function filterSettingsNav(
  query: string,
  translate: (key: MessageKey) => string,
  groups: readonly SettingsNavGroup[] = SETTINGS_NAV_GROUPS,
): SettingsNavGroup[] {
  const keyword = query.trim().toLowerCase()
  if (!keyword) return groups.map((group) => ({ ...group, items: [...group.items] }))

  return groups
    .map((group) => {
      const groupHit = translate(group.titleKey).toLowerCase().includes(keyword)
      const items = group.items.filter(
        (item) => groupHit || translate(item.labelKey).toLowerCase().includes(keyword),
      )
      return { ...group, items }
    })
    .filter((group) => group.items.length > 0)
}
