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
import {
  buildEntryGroups,
  shouldShowKnowledgeEntry,
} from './foreground-panel-content'

type EntryInput = Parameters<typeof buildEntryGroups>[0]

/** 构造默认放行全部入口的构建上下文 */
function makeInput(overrides: Partial<EntryInput> = {}): EntryInput {
  return {
    t: (key) => key,
    router: { push: vi.fn() },
    nav: { knowledge: true, skills: true, plugins: true, more: true },
    libraryEnabled: false,
    discoveryEnabled: false,
    taskLedgerEnabled: true,
    showKnowledgeEntry: true,
    canWriteTask: true,
    canReadTaskOverview: true,
    canReadAutomation: true,
    canReadSkills: true,
    canReadBots: true,
    canReadServices: true,
    ...overrides,
  }
}

describe('shouldShowKnowledgeEntry 知识库入口显隐', () => {
  it('后台关闭知识库时始终不展示', () => {
    expect(
      shouldShowKnowledgeEntry({
        navKnowledge: false,
        libraryEnabled: true,
        canReadKnowledge: true,
        canReadDrive: true,
      })
    ).toBe(false)
  })

  it('资料库关闭时仅知识库读码可展示入口', () => {
    expect(
      shouldShowKnowledgeEntry({
        navKnowledge: true,
        libraryEnabled: false,
        canReadKnowledge: true,
        canReadDrive: false,
      })
    ).toBe(true)
    expect(
      shouldShowKnowledgeEntry({
        navKnowledge: true,
        libraryEnabled: false,
        canReadKnowledge: false,
        canReadDrive: true,
      })
    ).toBe(false)
  })

  it('资料库开启时知识库或文件库任一读码可展示入口', () => {
    expect(
      shouldShowKnowledgeEntry({
        navKnowledge: true,
        libraryEnabled: true,
        canReadKnowledge: false,
        canReadDrive: true,
      })
    ).toBe(true)
    expect(
      shouldShowKnowledgeEntry({
        navKnowledge: true,
        libraryEnabled: true,
        canReadKnowledge: false,
        canReadDrive: false,
      })
    ).toBe(false)
  })
})

describe('buildEntryGroups 基础功能入口构建', () => {
  it('发现引导关闭时保持平铺顺序、快捷键与跳转目标', () => {
    const push = vi.fn()
    const input = makeInput({ router: { push } })
    const groups = buildEntryGroups(input)

    expect(groups).toHaveLength(1)
    expect(groups[0].title).toBe('')
    expect(groups[0].items.map((item) => item.key)).toEqual([
      'new-task',
      'task-ledger',
      'automation',
      'knowledge',
      'skill',
      'bot-group',
      'plugin',
    ])
    expect(groups[0].items.map((item) => item.hotkey)).toEqual(['n', 't', 'a', 'k', 'j', 'b', 'p'])
    expect(groups[0].items.find((item) => item.key === 'task-ledger')?.hint).toBe(
      'nav.taskLedger.hint'
    )
    groups[0].items.find((item) => item.key === 'new-task')?.onClick?.()
    groups[0].items.find((item) => item.key === 'knowledge')?.onClick?.()
    expect(push).toHaveBeenNthCalledWith(1, '/')
    expect(push).toHaveBeenNthCalledWith(2, '/knowledge')
  })

  it('发现引导开启时按工作区/协作分组并补充悬停说明', () => {
    const groups = buildEntryGroups(makeInput({ discoveryEnabled: true }))

    expect(groups.map((group) => group.title)).toEqual([
      'nav.groups.workspace',
      'nav.groups.collaboration',
    ])
    expect(groups[0].items.map((item) => item.key)).toEqual([
      'new-task',
      'task-ledger',
      'automation',
      'knowledge',
      'skill',
    ])
    expect(groups[1].items.map((item) => item.key)).toEqual(['bot-group', 'services'])
    expect(groups[0].items.find((item) => item.key === 'automation')?.hint).toBe(
      'nav.automation.hint'
    )
    expect(groups[1].items.find((item) => item.key === 'bot-group')?.hint).toBe('nav.bots.hint')
    expect(groups[1].items.find((item) => item.key === 'services')?.hint).toBe(
      'nav.services.hint'
    )
  })

  it('资料库开启时入口升级为资料库并使用 /library 路由', () => {
    const push = vi.fn()
    const groups = buildEntryGroups(
      makeInput({ router: { push }, libraryEnabled: true })
    )
    const libraryItem = groups[0].items.find((item) => item.key === 'library')

    expect(libraryItem?.label).toBe('nav.library')
    expect(libraryItem?.hotkey).toBe('k')
    libraryItem?.onClick?.()
    expect(push).toHaveBeenCalledWith('/library')
  })

  it('无权限或后台隐藏的入口不生成', () => {
    const groups = buildEntryGroups(
      makeInput({
        discoveryEnabled: true,
        nav: { knowledge: true, skills: true, plugins: false, more: true },
        taskLedgerEnabled: false,
        showKnowledgeEntry: false,
        canWriteTask: false,
        canReadAutomation: false,
        canReadSkills: false,
        canReadBots: false,
        canReadServices: false,
      })
    )

    expect(groups[0].items).toHaveLength(0)
    expect(groups[1].items).toHaveLength(0)
  })

  it('平铺模式下后台隐藏插件或不支持技能权限时过滤入口', () => {
    const groups = buildEntryGroups(
      makeInput({
        nav: { knowledge: true, skills: false, plugins: false, more: true },
        canReadSkills: false,
        showKnowledgeEntry: false,
      })
    )

    expect(groups[0].items.map((item) => item.key)).toEqual([
      'new-task',
      'task-ledger',
      'automation',
      'bot-group',
    ])
  })
})
