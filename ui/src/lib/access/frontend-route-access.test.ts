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

import { describe, expect, it } from 'vitest'
import {
  canAccessFrontendRoute,
  resolveFrontendRouteAccess,
} from './frontend-route-access'

describe('frontend-route-access', () => {
  it('根路径精确匹配任务读码', () => {
    expect(resolveFrontendRouteAccess('/')?.anyOf).toEqual(['asset.task.read'])
  })

  it('会话详情与任务页匹配对应规则', () => {
    expect(resolveFrontendRouteAccess('/sessions/abc')?.anyOf).toEqual(['asset.task.read'])
    expect(resolveFrontendRouteAccess('/tasks')?.anyOf).toEqual(['asset.task.overview.read'])
    expect(resolveFrontendRouteAccess('/automation')?.anyOf).toEqual(['asset.automation.read'])
    expect(resolveFrontendRouteAccess('/knowledge')?.anyOf).toEqual([
      'asset.library.knowledge.read',
    ])
    expect(resolveFrontendRouteAccess('/library')?.anyOf).toEqual([
      'asset.library.knowledge.read',
      'asset.library.drive.read',
    ])
    expect(resolveFrontendRouteAccess('/skills')?.anyOf).toEqual(['asset.skill.read'])
    expect(resolveFrontendRouteAccess('/bots')?.anyOf).toEqual(['asset.bot.read'])
    expect(resolveFrontendRouteAccess('/services')?.anyOf).toEqual([
      'asset.mcp.read',
      'asset.a2a.read',
    ])
  })

  it('管理台、组织控制台、公共页与未知路径不受前台规则约束', () => {
    for (const pathname of [
      '/admin',
      '/admin/users',
      '/organization',
      '/login',
      '/callback',
      '/recovery',
      '/drive/public/token',
      '/unknown',
      '',
    ]) {
      expect(resolveFrontendRouteAccess(pathname)).toBeNull()
      expect(canAccessFrontendRoute(pathname, () => false)).toBe(true)
    }
  })

  it('任一读码满足即可访问 / 无读码拒绝访问', () => {
    const driveOnly = (code: string) => code === 'asset.library.drive.read'
    expect(canAccessFrontendRoute('/library', driveOnly)).toBe(true)
    expect(canAccessFrontendRoute('/knowledge', driveOnly)).toBe(false)

    const mcpRead = (code: string) => code === 'asset.mcp.read'
    expect(canAccessFrontendRoute('/services', mcpRead)).toBe(true)
    expect(canAccessFrontendRoute('/services', () => false)).toBe(false)
    expect(canAccessFrontendRoute('/', () => false)).toBe(false)
  })
})
