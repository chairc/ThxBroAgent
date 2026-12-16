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

import { del, get, post, request } from './fetch'

/**
 * 技能中心 API（统一技能存储）
 *
 * 口径：展示安装量/收藏数；不存在客户端下载行为，不使用"下载量"。
 * 版本不可变：编辑/回滚都会新增版本。
 */

export interface SkillStats {
  uses: number
  tool_success_rate: number
  session_done_rate: number
  installs: number
  favorites: number
}

export interface SkillState {
  installed: boolean
  enabled: boolean
  favorite: boolean
}

export interface SkillItem {
  skill_id: string
  name: string
  description: string
  category: string
  tags: string[]
  keywords: string[]
  file_extensions: string[]
  scope: 'system' | 'personal' | 'public' | 'workspace' | string
  /** 技能属主(个人/工作空间技能治理视角展示) */
  owner_user_id: string
  source_type: 'builtin' | 'user_created' | 'conversation_summary' | 'imported' | string
  status: 'draft' | 'published' | 'archived' | string
  visibility: string
  /** 公开审核状态(draft/pending/approved/rejected); 个人技能默认为 draft */
  review_status: 'draft' | 'pending' | 'approved' | 'rejected' | string
  /** 审核说明/驳回原因(驳回时必填, 供作者修改) */
  review_reason?: string | null
  /** 审核完成时间 */
  reviewed_at?: string | null
  /** 提交公开审核时间 */
  submitted_at?: string | null
  enabled: boolean
  current_version_no: number
  current_version_id: string | null
  source_session_id: string
  source_message_id: string
  content?: string | null
  raw_content?: string | null
  stats: SkillStats
  state: SkillState
  created_at: string | null
  updated_at: string | null
}

export interface ListSkillData {
  skills: SkillItem[]
  total: number
  page: number
  page_size: number
}

export interface SkillVersionItem {
  version_id: string
  skill_id: string
  version_no: number
  content?: string | null
  body?: string | null
  metadata: Record<string, unknown>
  content_hash: string
  change_note: string
  review_status: string
  created_at: string | null
}

export interface SkillAssetItem {
  relative_path: string
  media_type: string
  content_hash: string
  size_bytes: number
}

export interface PackageParseResult {
  valid: boolean
  name: string
  description: string
  category: string
  tags: string[]
  keywords: string[]
  file_extensions: string[]
  body: string
  content: string
  metadata: Record<string, unknown>
  assets: SkillAssetItem[]
  errors: string[]
  warnings: string[]
}

export interface ExtractDraft {
  name: string
  description: string
  content: string
  source_session_id: string
  source_message_id: string
  source_type: string
  warnings: string[]
}

export interface ListSkillParams {
  q?: string
  scope?: string
  source_type?: string
  category?: string
  tag?: string
  /** 状态过滤(后端支持 draft/published/archived; 选择器仅取 published) */
  status?: string
  /** 是否包含已停用技能(默认 true; 技能中心页面传 false 隐藏停用项) */
  include_disabled?: boolean
  sort?: 'updated' | 'name'
  page?: number
  page_size?: number
}

export interface CreateSkillParams {
  name: string
  description: string
  content: string
  category?: string
  tags?: string[]
  keywords?: string[]
  file_extensions?: string[]
}

function buildPackageForm(files: File[]): FormData {
  const form = new FormData()
  const paths: string[] = []
  for (const file of files) {
    // webkitRelativePath 在目录上传时保留子目录结构
    const rel = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name
    paths.push(rel)
    form.append('files', file, file.name)
  }
  form.append('paths', JSON.stringify(paths))
  return form
}

export const skillCenterApi = {
  listSkills: (params: ListSkillParams = {}): Promise<ListSkillData> => {
    const search = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v) !== '') search.set(k, String(v))
    })
    const qs = search.toString()
    return get<ListSkillData>(`/skills${qs ? `?${qs}` : ''}`)
  },

  getSkill: (skillId: string): Promise<SkillItem> => get<SkillItem>(`/skills/${skillId}`),

  listVersions: (skillId: string): Promise<{ versions: SkillVersionItem[]; total: number }> =>
    get(`/skills/${skillId}/versions`),

  getVersion: (skillId: string, versionId: string): Promise<SkillVersionItem> =>
    get(`/skills/${skillId}/versions/${versionId}`),

  listAssets: (skillId: string): Promise<{ assets: SkillAssetItem[]; total: number }> =>
    get(`/skills/${skillId}/assets`),

  createSkill: (params: CreateSkillParams): Promise<SkillItem> => post<SkillItem>('/skills', params),

  updateSkill: (
    skillId: string,
    params: Partial<CreateSkillParams> & { change_note?: string },
  ): Promise<SkillItem> => {
    // 后端为 PATCH，fetch 封装的 put 是 PUT；此处直接使用 post 语义的 update 端点不存在，
    // 通过 request 发送 PATCH。
    return requestPatch<SkillItem>(`/skills/${skillId}`, params)
  },

  deleteSkill: (skillId: string): Promise<{ archived: boolean }> =>
    del<{ archived: boolean }>(`/skills/${skillId}`),

  setEnabled: (skillId: string, enabled: boolean): Promise<SkillItem> =>
    post<SkillItem>(`/skills/${skillId}/enable`, { enabled }),

  rollback: (skillId: string, versionId: string): Promise<{ version_id: string; version_no: number }> =>
    post(`/skills/${skillId}/rollback/${versionId}`),

  install: (skillId: string): Promise<{ installed: boolean }> =>
    post(`/skills/${skillId}/install`),

  uninstall: (skillId: string): Promise<{ installed: boolean }> =>
    post(`/skills/${skillId}/uninstall`),

  favorite: (skillId: string): Promise<{ favorite: boolean }> => post(`/skills/${skillId}/favorite`),

  unfavorite: (skillId: string): Promise<{ favorite: boolean }> => post(`/skills/${skillId}/unfavorite`),

  listMine: (
    kind: 'created' | 'installed' | 'favorites',
    params: { page?: number; page_size?: number; q?: string } = {},
  ): Promise<ListSkillData> => {
    const search = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v) !== '') search.set(k, String(v))
    })
    const qs = search.toString()
    return get<ListSkillData>(`/skills/mine/${kind}${qs ? `?${qs}` : ''}`)
  },

  parsePackage: (files: File[]): Promise<PackageParseResult> =>
    post<PackageParseResult>('/skills/package/parse', buildPackageForm(files)),

  savePackage: (files: File[]): Promise<SkillItem> =>
    post<SkillItem>('/skills/package/save', buildPackageForm(files)),

  extractDraft: (sessionId: string, messageId: string): Promise<ExtractDraft> =>
    post<ExtractDraft>('/skills/extract-draft', { session_id: sessionId, message_id: messageId }),

  saveDraft: (params: {
    session_id: string
    message_id: string
    name: string
    description: string
    content: string
  }): Promise<SkillItem> => post<SkillItem>('/skills/save-draft', params),

  /** 提交公开审核: 个人技能转 public 并进入待审(通过前仅属主可见) */
  submitReview: (skillId: string): Promise<SkillItem> => post<SkillItem>(`/skills/${skillId}/submit-review`),
}

/** fetch 封装未导出 PATCH 语法糖, 这里复用核心 request */
async function requestPatch<T>(endpoint: string, data: unknown): Promise<T> {
  return request<T>(endpoint, { method: 'PATCH', body: JSON.stringify(data) })
}
