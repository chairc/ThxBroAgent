'use client'

import { useEffect, useState } from 'react'
import { DEFAULT_UI_FEATURES, featuresApi, type UiFeatures } from '@/lib/api/features'

/**
 * 前端功能开关（U1-U8）
 *
 * 一次拉取 + 模块级缓存：会话内多次挂载不重复请求；
 * 请求失败静默回落默认值（全 false，等价改动前行为），不重试、不打扰用户。
 */
let cached: UiFeatures | null = null
let inflight: Promise<UiFeatures> | null = null

function load(): Promise<UiFeatures> {
  if (cached) return Promise.resolve(cached)
  if (!inflight) {
    inflight = featuresApi
      .getUiFeatures()
      .then((features) => {
        cached = { ...DEFAULT_UI_FEATURES, ...features }
        return cached
      })
      .catch(() => DEFAULT_UI_FEATURES)
      .finally(() => {
        inflight = null
      })
  }
  return inflight
}

export function useUiFeatures(): UiFeatures {
  const [features, setFeatures] = useState<UiFeatures>(cached ?? DEFAULT_UI_FEATURES)

  useEffect(() => {
    if (cached) return
    let alive = true
    void load().then((value) => {
      if (alive) setFeatures(value)
    })
    return () => {
      alive = false
    }
  }, [])

  return features
}
