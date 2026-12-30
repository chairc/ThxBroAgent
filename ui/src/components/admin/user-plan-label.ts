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

import { planNameKey } from '@/lib/plan-labels'
import type { MessageKey } from '@/i18n/types'
import type { AdminUser } from '@/lib/api/types'

/**
 * 解析用户套餐展示名
 *
 * 内置计划名称按语言本地化，缺失时回退用户记录中的计划名或计划标识
 *
 * Args:
 *   user: 用户记录（仅需计划名与计划标识）
 *   t: 翻译函数
 *
 * Returns:
 *   套餐展示名；用户既无计划名也无计划标识时返回 null
 */
export function resolveUserPlanLabel(
  user: Pick<AdminUser, 'plan_name' | 'plan_key'>,
  t: (key: MessageKey) => string,
): string | null {
  if (!user.plan_name && !user.plan_key) return null
  const nameKey = user.plan_name ? planNameKey(user.plan_name) : null
  return nameKey ? t(nameKey) : (user.plan_name ?? user.plan_key ?? null)
}
