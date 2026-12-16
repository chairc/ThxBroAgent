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

'use client'

import { useAuth } from '@/providers/auth-provider'

/**
 * 读取前台 asset 类读/写权限码
 *
 * 判定沿用 `useAuth().can`：已切换组织时查组织作用域权限，否则查平台作用域权限；
 * 超管直通。仅用于前台 UI 门控，不构成接口安全边界。
 *
 * Args:
 *   readCode: 读权限码
 *   writeCode: 写权限码；缺省时 `canWrite` 恒为 false
 *
 * Returns:
 *   `{ canRead, canWrite }`
 */
export function useAssetPermission(
  readCode: string,
  writeCode?: string,
): { canRead: boolean; canWrite: boolean } {
  const { can } = useAuth()
  return {
    canRead: can(readCode),
    canWrite: writeCode ? can(writeCode) : false,
  }
}
