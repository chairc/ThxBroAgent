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
