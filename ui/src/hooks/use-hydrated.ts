import { useSyncExternalStore } from 'react'

const noopSubscribe = () => () => {}

/**
 * SSR水合标记: 服务端渲染及客户端水合首帧返回false, 水合完成后返回true。
 *
 * 用于守护仅浏览器可用的渲染分支(如Radix Dialog的portal/自动id)。
 * 替代"useEffect + setMounted(true)"模式(react-hooks/set-state-in-effect为
 * error级): 本hook由React在快照切换时调度, 不产生同步setState渲染级联。
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  )
}
