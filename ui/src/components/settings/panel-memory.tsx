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

/**
 * 设置面板: 我的记忆
 *
 * 复用 `MemoryManager` 的数据与交互逻辑, 标题/说明由统一外壳
 * `SettingsPanelShell` 渲染, 与其余设置面板保持一致。
 */
import { MemoryManager } from '@/components/memory/memory-manager'
import { SettingsPanelShell } from '@/components/settings/panel-shell'

export function PanelMemory() {
  return (
    <SettingsPanelShell titleKey="memory.title" descriptionKey="memory.description">
      <MemoryManager />
    </SettingsPanelShell>
  )
}
