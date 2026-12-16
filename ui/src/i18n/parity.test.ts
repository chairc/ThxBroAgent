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

import { describe, expect, it } from 'vitest'
import { messages as enUS } from './messages/en-US'
import { messages as zhCN } from './messages/zh-CN'

/** 递归收集叶子键路径 */
function collectKeys(value: Record<string, unknown>, prefix = ''): string[] {
  return Object.entries(value).flatMap(([key, child]) => {
    const path = prefix ? `${prefix}.${key}` : key
    if (child !== null && typeof child === 'object') {
      return collectKeys(child as Record<string, unknown>, path)
    }
    return [path]
  })
}

describe('字典一致性', () => {
  it('en-US 与 zh-CN 键集合完全一致', () => {
    const sourceKeys = collectKeys(enUS).sort()
    const targetKeys = collectKeys(zhCN).sort()

    expect(targetKeys).toEqual(sourceKeys)
  })
})
