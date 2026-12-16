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

import type { ReactNode } from 'react'
import { useMotion } from '@/providers/motion-provider'

/**
 * 路由切换模板
 *
 * App Router 在每次导航时重新挂载 template, 因此可在挂载瞬间播放一次入场动画。
 * 仅包裹页面内容(侧栏在 layout 中, 不参与重绘), 保证导航时视觉连续。
 */
export default function Template({ children }: { children: ReactNode }) {
  const { enabled } = useMotion()

  return <div className={enabled ? 'motion-route h-full' : 'h-full'}>{children}</div>
}
