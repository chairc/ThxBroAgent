import { describe, expect, it, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { CollapsibleBlock } from './collapsible-block'
import { MotionProvider } from '@/providers/motion-provider'
import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'

describe('CollapsibleBlock 动效开关', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('开启时带折叠过渡标记', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'on')
    const { container } = render(
      <MotionProvider>
        <CollapsibleBlock expanded>
          <span>内容</span>
        </CollapsibleBlock>
      </MotionProvider>,
    )
    expect(container.querySelector('.motion-collapse')).not.toBeNull()
    expect(screen.getByText('内容')).toBeInTheDocument()
  })

  it('关闭时不追加折叠过渡标记', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    const { container } = render(
      <MotionProvider>
        <CollapsibleBlock expanded>
          <span>内容</span>
        </CollapsibleBlock>
      </MotionProvider>,
    )
    expect(container.querySelector('.motion-collapse')).toBeNull()
  })

  it('初始收起时不渲染内容', () => {
    const { container } = render(
      <MotionProvider>
        <CollapsibleBlock expanded={false}>
          <span>内容</span>
        </CollapsibleBlock>
      </MotionProvider>,
    )
    expect(container.textContent).toBe('')
  })
})
