'use client'

/**
 * 设置面板: 我的记忆
 *
 * 直接复用页面级 `MemoryManager`(同一套增删与项目筛选逻辑), 仅隐藏其标题区
 * 内置的侧栏开关按钮 —— 弹窗内没有侧栏可展开。
 */
import { MemoryManager } from '@/components/memory/memory-manager'

export function PanelMemory() {
  return (
    <div className="h-full [&_[data-sidebar=trigger]]:hidden">
      <MemoryManager />
    </div>
  )
}
