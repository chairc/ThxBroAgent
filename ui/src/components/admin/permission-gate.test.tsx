import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { PermissionGate } from './permission-gate'

const state = vi.hoisted(() => ({ granted: true }))

vi.mock('@/providers/auth-provider', () => ({
  useAuth: () => ({ can: () => state.granted }),
}))

describe('PermissionGate', () => {
  it('有权限时渲染子节点', () => {
    state.granted = true
    render(
      <PermissionGate code="admin.users.write">
        <span>allowed</span>
      </PermissionGate>,
    )
    expect(screen.getByText('allowed')).toBeInTheDocument()
  })

  it('无权限时渲染替代内容', () => {
    state.granted = false
    render(
      <PermissionGate code="admin.users.write" fallback={<span>denied</span>}>
        <span>allowed</span>
      </PermissionGate>,
    )
    expect(screen.queryByText('allowed')).toBeNull()
    expect(screen.getByText('denied')).toBeInTheDocument()
  })

  it('无权限且未提供替代内容时不渲染任何内容', () => {
    state.granted = false
    const { container } = render(
      <PermissionGate code="admin.users.write">
        <span>allowed</span>
      </PermissionGate>,
    )
    expect(container).toBeEmptyDOMElement()
  })
})
