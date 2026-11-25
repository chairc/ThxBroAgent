import { del, get, post } from './fetch'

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

/** 记忆类别展示配置(与后端 MemoryCategory 对齐) */
export const MEMORY_CATEGORY_META: Record<
  UserMemoryItem['category'],
  { label: string; description: string }
> = {
  preference: { label: '偏好', description: '表达/流程/工具习惯' },
  fact: { label: '事实', description: '身份/环境/稳定约束' },
  project: { label: '项目', description: '长期项目关键背景' },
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
