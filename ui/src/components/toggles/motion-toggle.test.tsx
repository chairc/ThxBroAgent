import { describe, expect, it, beforeEach } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MotionProvider } from '@/providers/motion-provider'
import { MotionToggle } from './motion-toggle'
import { MOTION_STORAGE_KEY } from '@/lib/ui/motion'

describe('MotionToggle', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('默认开启（跟随系统）并可通过开关关闭', () => {
    render(
      <MotionProvider>
        <MotionToggle />
      </MotionProvider>,
    )

    const control = screen.getByRole('switch', { name: '界面动效' })
    expect(control.getAttribute('data-state')).toBe('checked')

    fireEvent.click(control)

    expect(window.localStorage.getItem(MOTION_STORAGE_KEY)).toBe('off')
    expect(control.getAttribute('data-state')).toBe('unchecked')
    expect(document.documentElement.getAttribute('data-motion')).toBe('off')
  })

  it('关闭后再次点击恢复为强制开启', () => {
    window.localStorage.setItem(MOTION_STORAGE_KEY, 'off')
    render(
      <MotionProvider>
        <MotionToggle />
      </MotionProvider>,
    )

    const control = screen.getByRole('switch', { name: '界面动效' })
    expect(control.getAttribute('data-state')).toBe('unchecked')

    fireEvent.click(control)

    expect(window.localStorage.getItem(MOTION_STORAGE_KEY)).toBe('on')
    expect(control.getAttribute('data-state')).toBe('checked')
  })
})
