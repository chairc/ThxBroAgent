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

import { del, get, post, put } from './fetch'

/**
 * 组织控制台 API
 *
 * 独立的请求层，对应后端 `/organization/**`；不引用 `lib/api/admin.ts`，
 * 也不请求任何 `/admin/**` 端点。
 */

/** 组织信息 */
export type OrganizationInfo = {
  org_id: string
  slug: string
  name: string
  description: string
  owner_user_id: string
  owner_username?: string | null
  status: string
  member_count: number
  plan_key?: string | null
  plan_name?: string | null
  created_at?: string | null
}

/** 组织内角色摘要 */
export type OrganizationRoleBrief = {
  role_id: string
  key: string
  name: string
}

/** 组织成员 */
export type OrganizationMember = {
  user_id: string
  username: string
  display_name?: string | null
  email?: string | null
  platform_role: string
  member_status: string
  role_ids: string[]
  roles: OrganizationRoleBrief[]
  joined_at?: string | null
}

/** 成员列表响应 */
export type OrganizationMemberList = {
  org_id: string
  members: OrganizationMember[]
}

/** 可加入组织的普通用户 */
export type OrganizationCandidate = {
  user_id: string
  username: string
  display_name?: string | null
  email?: string | null
}

/** 分页元数据 */
export type OrganizationPagination = {
  page: number
  page_size: number
  total: number
  total_pages: number
}

/** 候选用户列表响应 */
export type OrganizationCandidateList = {
  users: OrganizationCandidate[]
  pagination: OrganizationPagination
}

/** 组织可配置权限码 */
export type OrganizationPermission = {
  code: string
  resource: string
  action: string
  category: string
  surface: string
  name: string
  description: string
  is_builtin: boolean
}

/** 组织权限目录 */
export type OrganizationPermissionList = {
  permissions: OrganizationPermission[]
  categories: Record<string, OrganizationPermission[]>
}

/** 组织角色 */
export type OrganizationRole = {
  role_id: string
  org_id?: string | null
  key: string
  name: string
  description: string
  is_system: boolean
  scope: string
  permission_codes: string[]
  assignment_count: number
}

/** 组织角色列表 */
export type OrganizationRoleList = {
  roles: OrganizationRole[]
}

/** 授权审计事件 */
export type OrganizationAuditEvent = {
  id: string
  scope: string
  org_id?: string | null
  actor_user_id: string
  actor_role: string
  action: string
  target_type: string
  target_id?: string | null
  target_user_id?: string | null
  detail: Record<string, unknown>
  occurred_at?: string | null
}

/** 授权审计查询结果 */
export type OrganizationAuditList = {
  events: OrganizationAuditEvent[]
  pagination: OrganizationPagination
}

export const organizationApi = {
  /** 我可管理的组织 */
  listManageable: (): Promise<OrganizationInfo[]> =>
    get<OrganizationInfo[]>('/organization/organizations'),

  /** 组织详情 */
  getOrganization: (orgId: string): Promise<OrganizationInfo> =>
    get<OrganizationInfo>(`/organization/organizations/${orgId}`),

  /** 更新组织信息 */
  updateOrganization: (
    orgId: string,
    params: { name?: string; description?: string; status?: string; owner_user_id?: string },
  ): Promise<OrganizationInfo> =>
    put<OrganizationInfo>(`/organization/organizations/${orgId}`, params),

  /** 成员列表 */
  listMembers: (orgId: string): Promise<OrganizationMemberList> =>
    get<OrganizationMemberList>(`/organization/organizations/${orgId}/members`),

  /** 添加成员 */
  addMember: (
    orgId: string,
    params: { user_id: string; role_ids: string[] },
  ): Promise<OrganizationMember> =>
    post<OrganizationMember>(`/organization/organizations/${orgId}/members`, params),

  /** 调整成员组织角色 */
  updateMemberRoles: (
    orgId: string,
    userId: string,
    roleIds: string[],
  ): Promise<OrganizationMember> =>
    put<OrganizationMember>(
      `/organization/organizations/${orgId}/members/${userId}`,
      { role_ids: roleIds },
    ),

  /** 移除成员 */
  removeMember: (orgId: string, userId: string): Promise<void> =>
    del<void>(`/organization/organizations/${orgId}/members/${userId}`),

  /** 候选普通用户 */
  listCandidates: (
    orgId: string,
    params?: { search?: string; exact?: string; page?: number; page_size?: number },
  ): Promise<OrganizationCandidateList> => {
    const query = new URLSearchParams()
    if (params?.search) query.set('search', params.search)
    if (params?.exact) query.set('exact', params.exact)
    if (params?.page) query.set('page', String(params.page))
    if (params?.page_size) query.set('page_size', String(params.page_size))
    const qs = query.toString()
    return get<OrganizationCandidateList>(
      qs
        ? `/organization/organizations/${orgId}/candidates?${qs}`
        : `/organization/organizations/${orgId}/candidates`,
    )
  },

  /** 组织权限目录（服务端白名单） */
  listPermissions: (orgId: string): Promise<OrganizationPermissionList> =>
    get<OrganizationPermissionList>(`/organization/organizations/${orgId}/permissions`),

  /** 组织角色列表 */
  listRoles: (orgId: string): Promise<OrganizationRoleList> =>
    get<OrganizationRoleList>(`/organization/organizations/${orgId}/roles`),

  /** 创建自定义组织角色 */
  createRole: (
    orgId: string,
    params: { key: string; name: string; description?: string; permission_codes?: string[] },
  ): Promise<OrganizationRole> =>
    post<OrganizationRole>(`/organization/organizations/${orgId}/roles`, params),

  /** 更新组织角色 */
  updateRole: (
    orgId: string,
    roleId: string,
    params: { name?: string; description?: string; permission_codes?: string[] },
  ): Promise<OrganizationRole> =>
    put<OrganizationRole>(`/organization/organizations/${orgId}/roles/${roleId}`, params),

  /** 删除组织角色 */
  deleteRole: (orgId: string, roleId: string): Promise<void> =>
    del<void>(`/organization/organizations/${orgId}/roles/${roleId}`),

  /** 组织授权审计（强制按当前组织过滤） */
  listAudit: (
    orgId: string,
    params?: { page?: number; page_size?: number; action?: string },
  ): Promise<OrganizationAuditList> => {
    const query = new URLSearchParams()
    if (params?.page) query.set("page", String(params.page))
    if (params?.page_size) query.set("page_size", String(params.page_size))
    if (params?.action) query.set("action", params.action)
    const qs = query.toString()
    return get<OrganizationAuditList>(
      qs
        ? `/organization/organizations/${orgId}/authz-audit?${qs}`
        : `/organization/organizations/${orgId}/authz-audit`,
    )
  },
}
