import { describe, expect, it } from 'vitest'
import {
  DEFAULT_MOTION_PREFERENCE,
  MOTION_ATTR,
  MOTION_STORAGE_KEY,
  normalizeMotionPreference,
  resolveMotionEnabled,
} from './motion'

describe('motion 偏好解析', () => {
  it('默认跟随系统', () => {
    expect(DEFAULT_MOTION_PREFERENCE).toBe('system')
    expect(MOTION_STORAGE_KEY).toBe('ui-motion-preference')
    expect(MOTION_ATTR).toBe('data-motion')
  })

  it('合法偏好原样保留，非法值回落 system', () => {
    expect(normalizeMotionPreference('on')).toBe('on')
    expect(normalizeMotionPreference('off')).toBe('off')
    expect(normalizeMotionPreference('system')).toBe('system')
    expect(normalizeMotionPreference(null)).toBe('system')
    expect(normalizeMotionPreference('ON')).toBe('system')
  })

  it('system 跟随系统设置', () => {
    expect(resolveMotionEnabled({ preference: 'system', systemReducedMotion: false })).toBe(true)
    expect(resolveMotionEnabled({ preference: 'system', systemReducedMotion: true })).toBe(false)
  })

  it('on 显式覆盖系统设置', () => {
    expect(resolveMotionEnabled({ preference: 'on', systemReducedMotion: false })).toBe(true)
    expect(resolveMotionEnabled({ preference: 'on', systemReducedMotion: true })).toBe(true)
  })

  it('off 恒关闭', () => {
    expect(resolveMotionEnabled({ preference: 'off', systemReducedMotion: false })).toBe(false)
    expect(resolveMotionEnabled({ preference: 'off', systemReducedMotion: true })).toBe(false)
  })
})
