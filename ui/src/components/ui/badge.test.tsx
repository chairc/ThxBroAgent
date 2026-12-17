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

import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { Badge, badgeVariants } from './badge'

describe('Badge', () => {
  it('默认变体渲染与既有行为一致', () => {
    render(<Badge>默认</Badge>)
    const badge = screen.getByText('默认')
    expect(badge).toHaveClass('bg-primary', 'text-primary-foreground')
    expect(badge.getAttribute('data-variant')).toBe('default')
  })

  it('新增状态软徽标使用语义 token', () => {
    const cases = [
      ['success', 'bg-success-surface', 'text-success-foreground', 'border-success-border'],
      ['warning', 'bg-warning-surface', 'text-warning-foreground', 'border-warning-border'],
      ['info', 'bg-info-surface', 'text-info-foreground', 'border-info-border'],
    ] as const

    for (const [variant, surface, foreground, border] of cases) {
      const classes = badgeVariants({ variant })
      expect(classes).toContain(surface)
      expect(classes).toContain(foreground)
      expect(classes).toContain(border)
    }
  })

  it('新增变体不改变既有变体的类', () => {
    expect(badgeVariants({ variant: 'destructive' })).toContain('text-white')
    expect(badgeVariants({ variant: 'outline' })).toContain('border-border')
    expect(badgeVariants({ variant: 'secondary' })).toContain('bg-secondary')
  })
})
