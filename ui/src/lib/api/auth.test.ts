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

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  del: vi.fn(),
}))

vi.mock('./fetch', () => ({
  get: mocks.get,
  post: mocks.post,
  del: mocks.del,
  getApiBaseUrl: () => 'https://api.example.com/api',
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

describe('authApi 第三方首登补验证', () => {
  beforeEach(() => {
    mocks.post.mockReset()
  })

  it('验证码请求携带待注册凭据与邮箱渠道', async () => {
    mocks.post.mockResolvedValue({ challenge_id: 'c1', expires_in: 300, resend_after: 60 })

    await authApi.requestThirdPartyRegistrationChallenge({
      pending_token: 'pending-1',
      channel: 'email',
      address: 'a@example.com',
    })

    expect(mocks.post).toHaveBeenCalledWith('/auth/third-party/registration/challenges', {
      pending_token: 'pending-1',
      channel: 'email',
      address: 'a@example.com',
    })
  })

  it('完成注册按平台编码 POST 完整补验证参数', async () => {
    mocks.post.mockResolvedValue({ access_token: 'a' })

    await authApi.completeThirdPartyRegistration('github', {
      pending_token: 'pending-1',
      challenge_id: 'c1',
      address: 'a@example.com',
      verification_code: '123456',
      username: 'alice',
      password: 'password123',
    })

    expect(mocks.post).toHaveBeenCalledWith('/auth/third-party/github/complete-registration', {
      pending_token: 'pending-1',
      challenge_id: 'c1',
      address: 'a@example.com',
      verification_code: '123456',
      username: 'alice',
      password: 'password123',
    })
  })
})

describe('authApi 账号注销与恢复', () => {
  beforeEach(() => {
    mocks.get.mockReset()
    mocks.post.mockReset()
  })

  it('影响预览走 GET 契约路径', async () => {
    mocks.get.mockResolvedValue({ user_id: 'u1' })

    await authApi.getAccountDeletionImpact()

    expect(mocks.get).toHaveBeenCalledWith('/auth/account-deletion/impact')
  })

  it('注销确认验证码与注销提交使用约定路径', async () => {
    mocks.post.mockResolvedValue({ challenge_id: 'c1', expires_in: 300, resend_after: 60 })

    await authApi.requestAccountDeletionChallenge()
    expect(mocks.post).toHaveBeenCalledWith('/auth/account-deletion/challenges', {})

    await authApi.requestAccountDeletion({ verification_type: 'password', password: 'p' })
    expect(mocks.post).toHaveBeenCalledWith('/auth/account-deletion', {
      verification_type: 'password',
      password: 'p',
    })
  })

  it('恢复期验证码与取消注销使用公开路径', async () => {
    mocks.post.mockResolvedValue({ challenge_id: 'c1', expires_in: 300, resend_after: 60 })

    await authApi.requestAccountDeletionRecoveryChallenge('a@example.com')
    expect(mocks.post).toHaveBeenCalledWith('/auth/account-deletion/recovery-challenges', {
      email: 'a@example.com',
    })

    await authApi.cancelAccountDeletion({
      identifier: 'a@example.com',
      verification_type: 'email',
      challenge_id: 'c1',
      verification_code: '123456',
    })
    expect(mocks.post).toHaveBeenCalledWith('/auth/account-deletion/cancel', {
      identifier: 'a@example.com',
      verification_type: 'email',
      challenge_id: 'c1',
      verification_code: '123456',
    })
  })
})

describe('authApi.logout', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('显式携带访问令牌与刷新令牌通知后端登出', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))

    await authApi.logout({ accessToken: 'access-1', refreshToken: 'refresh-1' })

    expect(fetchMock).toHaveBeenCalledWith('https://api.example.com/api/auth/logout', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: 'Bearer access-1',
        'X-Refresh-Token': 'refresh-1',
      },
    })
  })

  it('缺少刷新令牌时发送空刷新头', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))

    await authApi.logout({ accessToken: 'access-1' })

    expect(fetchMock).toHaveBeenCalledWith(
      'https://api.example.com/api/auth/logout',
      expect.objectContaining({
        headers: expect.objectContaining({ 'X-Refresh-Token': '' }),
      })
    )
  })

  it('后端不可达时静默忽略不影响本地登出', async () => {
    fetchMock.mockRejectedValue(new Error('network down'))

    await expect(authApi.logout({ accessToken: 'access-1' })).resolves.toBeUndefined()
  })
})
