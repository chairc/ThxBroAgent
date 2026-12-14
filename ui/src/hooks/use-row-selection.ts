'use client'

import { useCallback, useMemo, useState } from 'react'

/**
 * 表格多选状态
 *
 * 只维护"已选 id 集合"，不持有行数据；切换页码或筛选后由调用方
 * 决定是否 `clear()`，避免选中项与当前页脱节。
 */
export type RowSelection = Readonly<{
  selected: ReadonlySet<string>
  count: number
  isSelected: (id: string) => boolean
  toggle: (id: string) => void
  toggleAll: (ids: readonly string[], checked: boolean) => void
  clear: () => void
}>

/**
 * 行选择 Hook
 *
 * Returns:
 *   选择集合与操作方法（方法引用稳定）
 */
export function useRowSelection(): RowSelection {
  const [selected, setSelected] = useState<Set<string>>(() => new Set())

  const isSelected = useCallback((id: string) => selected.has(id), [selected])

  const toggle = useCallback((id: string) => {
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  const toggleAll = useCallback((ids: readonly string[], checked: boolean) => {
    setSelected((current) => {
      const next = new Set(current)
      for (const id of ids) {
        if (checked) next.add(id)
        else next.delete(id)
      }
      return next
    })
  }, [])

  const clear = useCallback(() => setSelected(new Set()), [])

  return useMemo(() => ({
    selected,
    count: selected.size,
    isSelected,
    toggle,
    toggleAll,
    clear,
  }), [selected, isSelected, toggle, toggleAll, clear])
}
