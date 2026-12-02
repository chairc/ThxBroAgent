import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  del: vi.fn(),
}))

vi.mock('./fetch', () => ({
  get: mocks.get,
  post: mocks.post,
  del: mocks.del,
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

describe('authApi 第三方登录', () => {
  beforeEach(() => {
    mocks.get.mockReset()
    mocks.post.mockReset()
    mocks.del.mockReset()
  })

  it('发起授权时携带 intent 与当前回调地址', async () => {
    mocks.get.mockResolvedValue({ authorize_url: 'https://github.com/x', callback_url: 'c' })

    await authApi.getThirdPartyAuthorizeUrl('github', 'bind')

    expect(mocks.get).toHaveBeenCalledWith('/auth/third-party/github/authorize', {
      intent: 'bind',
      callback_uri: 'https://app.example.com/callback',
    })
  })

  it('回调用 code 与 state POST 到服务端', async () => {
    mocks.post.mockResolvedValue({ bound: true, provider_code: 'github', subject_masked: 'gh-***-1' })

    const result = await authApi.thirdPartyCallback('github', { code: 'c1', state: 's1' })

    expect(mocks.post).toHaveBeenCalledWith('/auth/third-party/github/callback', {
      code: 'c1',
      state: 's1',
    })
    expect(result).toEqual({
      bound: true,
      provider_code: 'github',
      subject_masked: 'gh-***-1',
    })
  })

  it('查询绑定列表与解绑使用约定路径', async () => {
    mocks.get.mockResolvedValue({ bindings: [] })
    mocks.del.mockResolvedValue({ removed: true })

    await authApi.listThirdPartyBindings()
    await authApi.unbindThirdParty('binding-1')

    expect(mocks.get).toHaveBeenCalledWith('/auth/third-party/bindings')
    expect(mocks.del).toHaveBeenCalledWith('/auth/third-party/bindings/binding-1')
  })

  it('解绑失败时向上抛出错误供界面提示', async () => {
    mocks.del.mockRejectedValue(new Error('Please set a password or link another sign-in method first'))

    await expect(authApi.unbindThirdParty('binding-1')).rejects.toThrow(
      'Please set a password or link another sign-in method first'
    )
  })
})
