import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}))

vi.mock('./fetch', () => ({
  get: mocks.get,
  post: mocks.post,
  getCurrentCallbackUri: () => 'https://app.example.com/callback',
}))

import { authApi } from './auth'

describe('authApi.ssoCallback', () => {
  beforeEach(() => {
    mocks.post.mockReset()
    mocks.post.mockResolvedValue({ access_token: 'a' })
  })

  it('透传 code 与 state', async () => {
    await authApi.ssoCallback({ code: 'code-1', state: 'state-1' })

    expect(mocks.post).toHaveBeenCalledWith('/auth/sso/callback', {
      code: 'code-1',
      state: 'state-1',
    })
  })

  it('未提供 state 时不伪造值', async () => {
    await authApi.ssoCallback({ code: 'code-1' })

    expect(mocks.post).toHaveBeenCalledWith('/auth/sso/callback', {
      code: 'code-1',
      state: undefined,
    })
  })
})
