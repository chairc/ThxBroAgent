import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { ContentGovernance } from './content-governance'

const state = vi.hoisted(() => ({
  /** 动效总开关 */
  motionEnabled: true,
  listAllMemories: vi.fn(),
  listAllPersonalSkills: vi.fn(),
}))

vi.mock('@/providers/motion-provider', () => ({
  useMotion: () => ({ enabled: state.motionEnabled }),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('@/lib/api', () => ({
  adminApi: {
    listAllMemories: state.listAllMemories,
    listAllPersonalSkills: state.listAllPersonalSkills,
  },
}))

vi.mock('@/lib/api/memory', () => ({
  memoryCategoryLabel: (category: string) => category,
}))

vi.mock('@/hooks/use-refresh', () => ({
  useRefresh: () => ({ refreshing: false, refresh: vi.fn() }),
}))

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))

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

/** 渲染内容治理视图 */
function renderGovernance() {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <ContentGovernance />
    </I18nProvider>,
  )
}

beforeEach(() => {
  state.motionEnabled = true
  state.listAllMemories.mockReset().mockResolvedValue({ memories: [] })
  state.listAllPersonalSkills.mockReset().mockResolvedValue({ skills: [] })
})

afterEach(() => {
  Reflect.deleteProperty(Element.prototype, 'animate')
})

describe('ContentGovernance 分区切换', () => {
  it('动效开启时切换记忆 / 技能播放内容入场', async () => {
    const animate = stubAnimate()
    renderGovernance()

    const group = await screen.findByRole('group')
    const options = within(group).getAllByRole('button')
    expect(options).toHaveLength(2)

    fireEvent.click(options[1])

    expect(animate).toHaveBeenCalledTimes(1)
    expect(animate.mock.calls[0][0]).toEqual([
      { opacity: 0, transform: 'translateY(6px) scale(0.995)' },
      { opacity: 1, transform: 'translateY(0) scale(1)' },
    ])
  })

  it('动效关闭时切换分区瞬时完成且无动画', async () => {
    state.motionEnabled = false
    const animate = stubAnimate()
    renderGovernance()

    const group = await screen.findByRole('group')
    const options = within(group).getAllByRole('button')

    fireEvent.click(options[1])

    expect(options[1]).toHaveAttribute('aria-pressed', 'true')
    expect(animate).not.toHaveBeenCalled()
  })
})
