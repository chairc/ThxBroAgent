import * as React from "react"

const MOBILE_BREAKPOINT = 768

/** 订阅断点变化, 由 useSyncExternalStore 驱动 */
function subscribe(onStoreChange: () => void): () => void {
  const mql = window.matchMedia(`(max-width: ${MOBILE_BREAKPOINT - 1}px)`)
  mql.addEventListener("change", onStoreChange)
  return () => mql.removeEventListener("change", onStoreChange)
}

function getSnapshot(): boolean {
  return window.innerWidth < MOBILE_BREAKPOINT
}

/** SSR 首帧统一按桌面端渲染, 与改造前 undefined -> false 的表现一致 */
function getServerSnapshot(): boolean {
  return false
}

/**
 * 当前视口是否为移动端
 *
 * Returns:
 *   宽度小于 768px 时为 true
 */
export function useIsMobile(): boolean {
  return React.useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot)
}
