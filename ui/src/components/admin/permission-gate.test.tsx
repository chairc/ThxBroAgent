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
