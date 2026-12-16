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
