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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { SkillReviewQueue } from './skill-review-queue'

const mocks = vi.hoisted(() => ({
  motionEnabled: true,
  canRead: true,
  canWrite: true,
  listSkillReviews: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({
    can: (code: string) => (
      code === 'admin.content.review.read' ? mocks.canRead : mocks.canWrite
    ),
  }),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: mocks.motionEnabled }),
}))

vi.mock('@/lib/api', () => ({
  adminApi: {
    listSkillReviews: mocks.listSkillReviews,
  },
}))

vi.mock('@/hooks/use-refresh', () => ({
  useRefresh: () => ({ refreshing: false, refresh: vi.fn() }),
}))

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

const REVIEW_ITEM = {
  skill_id: 'skill-1',
  name: 'demo-skill',
  description: 'demo',
  review_status: 'pending',
  review_reason: '',
  owner_user_id: 'user-1',
  submitted_at: '2026-12-01T10:00:00',
}

/** 记录 animate 调用 */
function stubAnimate() {
  const animate = vi.fn((...args: unknown[]) => {
    void args
    return { cancel: vi.fn() } as unknown as Animation
  })
  Object.defineProperty(Element.prototype, 'animate', {
    value: animate,
    configurable: true,
    writable: true,
  })
  return animate
}

function renderQueue() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <SkillReviewQueue />
    </I18nProvider>,
  )
}

beforeEach(() => {
  mocks.motionEnabled = true
  mocks.canRead = true
  mocks.canWrite = true
  mocks.listSkillReviews.mockReset().mockResolvedValue({ skills: [REVIEW_ITEM], total: 1 })
})

afterEach(() => {
  Reflect.deleteProperty(Element.prototype, 'animate')
})

describe('SkillReviewQueue', () => {
  it('动效开启时切换审核状态播放内容入场并带列表动效类', async () => {
    const animate = stubAnimate()
    const { container } = renderQueue()

    expect(await screen.findByText('demo-skill')).toBeInTheDocument()
    expect(container.querySelector('.motion-fade-up')).not.toBeNull()
    expect(container.querySelector('.motion-list-item')).not.toBeNull()

    fireEvent.click(screen.getByRole('button', { name: '已通过' }))

    expect(animate).toHaveBeenCalledTimes(1)
    expect(animate.mock.calls[0][0]).toEqual([
      { opacity: 0, transform: 'translateY(6px) scale(0.995)' },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ])
  })

  it('动效关闭时切换审核状态无动画且无列表动效类', async () => {
    mocks.motionEnabled = false
    const animate = stubAnimate()
    const { container } = renderQueue()

    expect(await screen.findByText('demo-skill')).toBeInTheDocument()
    expect(container.querySelector('.motion-fade-up, .motion-list-item')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: '已通过' }))

    expect(animate).not.toHaveBeenCalled()
  })
})
