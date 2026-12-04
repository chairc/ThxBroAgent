import { beforeEach, describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'

import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'
import { MotionProvider } from '@/providers/motion-provider'
import { RefreshableContent } from './refreshable-content'

describe('RefreshableContent 动效开关', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('动效开启时展示毛玻璃遮罩与旋转加载圈', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'on')
    const { container } = render(
      <MotionProvider>
        <RefreshableContent refreshing>
          <p>内容</p>
        </RefreshableContent>
      </MotionProvider>,
    )

    expect(screen.getByRole('status')).toBeTruthy()
    expect(container.querySelector('.backdrop-blur-sm')).not.toBeNull()
    expect(container.querySelector('.animate-spin')).not.toBeNull()
  })

  it('动效关闭时不渲染遮罩、加载圈与交互禁用', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    const { container } = render(
      <MotionProvider>
        <RefreshableContent refreshing>
          <p>内容</p>
        </RefreshableContent>
      </MotionProvider>,
    )

    expect(screen.queryByRole('status')).toBeNull()
    expect(container.querySelector('.backdrop-blur-sm')).toBeNull()
    expect(container.querySelector('.animate-spin')).toBeNull()
    expect(container.querySelector('.pointer-events-none')).toBeNull()
    expect(screen.getByText('内容')).toBeTruthy()
  })
})
