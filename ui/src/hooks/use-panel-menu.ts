'use client'

import { useCallback, useState } from 'react'
import { useSidebar } from '@/components/ui/sidebar'

/** 指针当前是否仍悬停在左侧面板上 */
function isPanelHovered(): boolean {
  if (typeof document === 'undefined') return false
  return Boolean(document.querySelector('[data-slot="sidebar-container"]')?.matches(':hover'))
}

/**
 * 左侧面板内的弹出菜单状态(点击展开)
 *
 * 菜单以 Portal 渲染、浮在面板之外, 鼠标移入菜单时面板会收到 mouseleave。
 * 故菜单展开期间通过 peekHold 锁定悬停浮层(不让面板收起), 关闭时释放:
 * - 鼠标已移出面板 → 连带收起浮层
 * - 鼠标仍在面板内 → 保持浮层, 由面板自身 mouseleave 收起
 */
export function usePanelMenu() {
  const { open: sidebarOpen, isMobile, openPeek, closePeekSoon, setPeekHold } = useSidebar()
  const [open, setOpen] = useState(false)

  const setMenuOpen = useCallback((next: boolean) => {
    setOpen(next)
    if (sidebarOpen || isMobile) return
    if (next) {
      openPeek()
      setPeekHold(true)
    } else {
      setPeekHold(false)
      if (!isPanelHovered()) closePeekSoon()
    }
  }, [sidebarOpen, isMobile, openPeek, closePeekSoon, setPeekHold])

  return { open, setMenuOpen }
}
