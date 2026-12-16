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
 * 本机模型收藏状态
 *
 * 收藏只保存在当前浏览器(localStorage), 供设置页星标与聊天选择器分组共用;
 * 同一页面内的多处使用通过自定义事件保持同步。
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  MODEL_FAVORITES_CHANGED_EVENT,
  readFavoriteModelIds,
  writeFavoriteModelIds,
} from '@/lib/chat/model-selection'

export function useModelFavorites(): {
  favoriteIds: string[]
  favoriteSet: Set<string>
  toggleFavorite: (modelId: string) => void
} {
  const [favoriteIds, setFavoriteIds] = useState<string[]>(() => readFavoriteModelIds())

  useEffect(() => {
    const refresh = () => setFavoriteIds(readFavoriteModelIds())
    window.addEventListener(MODEL_FAVORITES_CHANGED_EVENT, refresh)
    return () => window.removeEventListener(MODEL_FAVORITES_CHANGED_EVENT, refresh)
  }, [])

  const toggleFavorite = useCallback((modelId: string) => {
    const current = readFavoriteModelIds()
    const next = current.includes(modelId)
      ? current.filter((id) => id !== modelId)
      : [...current, modelId]
    writeFavoriteModelIds(next)
    setFavoriteIds(next)
    window.dispatchEvent(new Event(MODEL_FAVORITES_CHANGED_EVENT))
  }, [])

  const favoriteSet = useMemo(() => new Set(favoriteIds), [favoriteIds])

  return { favoriteIds, favoriteSet, toggleFavorite }
}
