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
 * 套餐豁免规则（与服务端 `domain/subscription/services/plan_exemption.py` 对齐）
 *
 * 超级管理员与平台管理员不受任何套餐计划约束；
 * 前端仅用于展示与旧响应缺字段时的兜底判断。
 */
export const PLAN_EXEMPT_ROLES = ['super_admin', 'admin'] as const

/** 判断平台身份是否豁免套餐约束 */
export function isPlanExemptRole(role: string | null | undefined): boolean {
  if (!role) return false
  return (PLAN_EXEMPT_ROLES as readonly string[]).includes(role.trim().toLowerCase())
}
