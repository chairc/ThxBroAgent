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

import { del, get, post } from './fetch'
import { resolveClientLocale } from '@/i18n/client'
import { translate } from '@/i18n/translate'
import type { MessageKey } from '@/i18n/types'

/**
 * 用户长期记忆模块 API（轨道三M1/L2）
 *
 * 记忆是跨会话沉淀的用户偏好与事实: 会话启动冻结快照注入 Planner/ReAct,
 * 会话内可经 memory_save/memory_search 工具读写; 管理页提供人工增删。
 */
export interface UserMemoryItem {
  memory_id: string
  content: string
  category: 'preference' | 'fact' | 'project'
  source_session_id: string
  /** 分域: shared=用户域 / isolated=Bot角色域 / project=项目域 */
  memory_scope: 'shared' | 'isolated' | 'project'
  /** 项目域记忆的归属项目(其他域为空串) */
  project_id: string
  created_at: string | null
  updated_at: string | null
}

export interface ListUserMemoryData {
  memories: UserMemoryItem[]
  total: number
}

export interface CreateUserMemoryParams {
  content: string
  category: 'preference' | 'fact' | 'project'
}

/** 记忆类别字典键(与后端 MemoryCategory 对齐) */
const MEMORY_CATEGORY_LABEL_KEYS: Record<UserMemoryItem['category'], MessageKey> = {
  preference: 'memory.category.preference',
  fact: 'memory.category.fact',
  project: 'memory.category.project',
}

/**
 * 记忆类别展示标签(未知类别回退原始值)
 *
 * Args:
 *   category: 后端返回的记忆类别
 *
 * Returns:
 *   本地化标签
 */
export function memoryCategoryLabel(category: string): string {
  const key = MEMORY_CATEGORY_LABEL_KEYS[category as UserMemoryItem['category']]
  return key ? translate(resolveClientLocale(), key) : category
}

export const memoryApi = {
  /** 我的记忆列表 */
  listMemories: (): Promise<ListUserMemoryData> => {
    return get<ListUserMemoryData>('/memories')
  },

  /** 手动新增记忆(与Agent memory_save同链路; 同文幂等) */
  createMemory: (params: CreateUserMemoryParams): Promise<{ created: boolean }> => {
    return post<{ created: boolean }>('/memories', params)
  },

  /** 删除记忆(软删, 会话不再注入/检索) */
  deleteMemory: (memoryId: string): Promise<{ deleted: boolean }> => {
    return del<{ deleted: boolean }>(`/memories/${memoryId}`)
  },
}
