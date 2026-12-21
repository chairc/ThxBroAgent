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

import { get, post, put, del } from "./fetch";
import type {
  AdminUserListData,
  AdminUser,
  AdminUserSessionsData,
  AdminAssetImpact,
  AdminAssetDispositionResult,
  AdminAssetOverview,
  DeleteUserOptions,
  AdminMCPServerListData,
  AdminMCPServerHealthData,
  AdminA2AServerListData,
  AdminMemoryListData,
  AdminDesktopReleaseListData,
  AdminDesktopReleaseItem,
  SkillUsageStatItem,
  AdminPersonalSkillListData,
  UserMcpPermissions,
  UserA2aPermissions,
  AdminToolPackListData,
  AdminToolLoadingStatus,
  CreateMCPServerParams,
  UpdateMCPServerParams,
  McpToolInfo,
  CreateA2AServerAdminParams,
  UpdateA2AServerParams,
  UpdateUserProfileParams,
  UserRole,
  ListUsersParams,
  UserServiceUsageData,
  ListUserServiceUsageParams,
  AdminUserServiceEnabledResult,
  AdminOwnershipTransferResult,
  AdminSkillReviewItem,
  AdminSkillReviewListData,
  ListSkillReviewsParams,
  AdminOrphanAssets,
  AdminIdentityProvider,
  AdminIdentityProviderListData,
  AdminIdentityProviderTestResult,
  AdminPendingDeletionListData,
  AdminOrganizationStatus,
  AdminOrganization,
  AdminOrganizationListData,
  AdminOrgMember,
  AdminOrgMemberListData,
  AdminOrgUserCandidateListData,
  AdminPermissionListData,
  AdminRole,
  AdminRoleListData,
  AdminEffectiveAccess,
  AdminPlan,
  AdminPlanListData,
  AdminSubscription,
  AdminCancelSubscriptionResult,
  CreateOrganizationParams,
  UpdateOrganizationParams,
  CreateRoleParams,
  UpdateRoleParams,
  UpdatePlanParams,
  CreatePlanParams,
  AssignSubscriptionParams,
  CreditGrantListData,
  CreditGrantResult,
  GrantCreditsParams,
  AdjustCreditsParams,
  CreditPricing,
} from "./types";

/**
 * 系统管理模块 API
 *
 * 对应后端 /admin 路由,所有端点需管理员权限。
 * 超管专属操作(增删改MCP/A2A服务)由后端路由策略 super_admin_only 校验，非超管即使持有同码也会被拒绝。
 */
export const adminApi = {
  // ==================== 用户管理 ====================

  /**
   * 用户列表(分页,含角色、状态、MCP/A2A权限摘要)
   * @param params 分页参数,不传时后端默认page=1,page_size=20
   */
  listUsers: (params?: ListUsersParams): Promise<AdminUserListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    if (params?.mcp_server) query.set("mcp_server", params.mcp_server);
    if (params?.a2a_server) query.set("a2a_server", params.a2a_server);
    if (params?.role) query.set("role", params.role);
    if (params?.search) query.set("search", params.search);
    const qs = query.toString();
    return get<AdminUserListData>(qs ? `/admin/users?${qs}` : "/admin/users");
  },

  /** Create a user (super-admin only); the initial password is never returned. */
  createUser: (params: {
    username: string;
    password: string;
    phone?: string;
    email?: string;
    role?: Exclude<UserRole, 'super_admin'>;
  }): Promise<AdminUser> => post<AdminUser>("/admin/users", params),

  /**
   * 更新用户角色(super_admin不可被修改,仅超级管理员可操作)
   */
  updateUserRole: (
    userId: string,
    role: UserRole,
  ): Promise<AdminUser> => {
    return put<AdminUser>(`/admin/users/${userId}/role`, {
      role,
    });
  },

  /** 启用/禁用用户(super_admin不可被禁用) */
  updateUserStatus: (userId: string, isActive: boolean): Promise<AdminUser> => {
    return put<AdminUser>(`/admin/users/${userId}/status`, { is_active: isActive });
  },

  /**
   * 更新用户基本信息(显示名/手机号/邮箱/头像,支持部分更新)
   * 仅传需要修改的字段,未传字段保持不变。
   */
  updateUserProfile: (userId: string, params: UpdateUserProfileParams): Promise<AdminUser> => {
    return put<AdminUser>(`/admin/users/${userId}/profile`, params);
  },

  /** 设置/重置用户手机号+密码登录的密码(仅超级管理员可操作) */
  setUserPassword: (userId: string, password: string): Promise<void> => {
    return put<void>(`/admin/users/${userId}/password`, { password });
  },

  /** 删除用户(仅超级管理员可操作,super_admin账户不可删除), 返回资产处置计数 */
  deleteUser: (userId: string, options?: DeleteUserOptions): Promise<AdminAssetDispositionResult> => {
    const query = new URLSearchParams();
    if (options?.confirmUserId) query.set("confirm_user_id", options.confirmUserId);
    if (options?.revokeInbound) query.set("revoke_inbound", "true");
    if (options?.forcePublic) query.set("force_public", "true");
    if (options?.archiveAssets) query.set("archive_assets", "true");
    const qs = query.toString();
    return del<AdminAssetDispositionResult>(qs ? `/admin/users/${userId}?${qs}` : `/admin/users/${userId}`);
  },

  /** 用户资产影响面预检(删除前盘查Bot/MCP/A2A/技能/入站凭证/会话) */
  getUserAssetImpact: (userId: string): Promise<AdminAssetImpact> => {
    return get<AdminAssetImpact>(`/admin/users/${userId}/asset-impact`);
  },

  /** 待注销账户列表(仅超管, 返回脱敏用户名与注销时间) */
  listPendingDeletions: (): Promise<AdminPendingDeletionListData> => {
    return get<AdminPendingDeletionListData>("/admin/users/deletion-requests");
  },

  /** 超管撤销待注销状态(恢复账户启用, 不恢复已下架资产) */
  cancelPendingDeletion: (userId: string): Promise<{ cancelled: boolean }> => {
    return post<{ cancelled: boolean }>(`/admin/users/${userId}/cancel-deletion`, {});
  },

  /**
   * 资产总览(仅超管): 按资产类型汇总 + 按属主分页明细
   *
   * 后端固定聚合查询, 只返回计数与用户基础信息, 不含URL/凭证。
   */
  getAssetOverview: (params?: {
    page?: number
    pageSize?: number
    search?: string
    role?: UserRole
  }): Promise<AdminAssetOverview> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.pageSize) query.set("page_size", String(params.pageSize));
    if (params?.search) query.set("search", params.search);
    if (params?.role) query.set("role", params.role);
    const qs = query.toString();
    return get<AdminAssetOverview>(qs ? `/admin/assets/overview?${qs}` : "/admin/assets/overview");
  },

  /**
   * 获取用户会话列表(需管理员权限: 平台管理员仅限其管理域授权用户,超管不限)
   * 返回该用户全部任务会话的列表信息(标题/状态/最新消息/未读数)。
   */
  getUserSessions: (userId: string): Promise<AdminUserSessionsData> => {
    return get<AdminUserSessionsData>(`/admin/users/${userId}/sessions`);
  },

  // ==================== MCP配置管理 ====================

  /** MCP服务列表(仅基础配置,不含工具列表) */
  listMCPServers: (params?: {
    page?: number;
    page_size?: number;
    search?: string;
  }): Promise<AdminMCPServerListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    if (params?.search) query.set("search", params.search);
    const qs = query.toString();
    return get<AdminMCPServerListData>(qs ? `/admin/mcp-servers?${qs}` : "/admin/mcp-servers");
  },

  /** MCP per-server健康与延迟快照(本副本口径,排障用) */
  getMCPServerHealth: (): Promise<AdminMCPServerHealthData> => {
    return get<AdminMCPServerHealthData>("/admin/mcp-servers/health");
  },

  // ==================== 工具包描述符(S3插件化) ====================

  /**
   * 工具包描述符列表(注册层元数据: 名称/版本/适用环境/效果声明/工具清单)
   * 只读端点,工具协议与执行器零改动;清单经类级@tool自省静态派生零漂移。
   */
  listToolPacks: (): Promise<AdminToolPackListData> => {
    return get<AdminToolPackListData>("/admin/tool-packs");
  },

  /**
   * U7 工具加载状态(只读): 模式/各组工具数/总工具数/降级原因
   * 切换配置需改 config.yaml 或 TOOL_LOADING_MODE/TOOL_LOADING_GROUPS 并重启。
   */
  getToolLoadingStatus: (): Promise<AdminToolLoadingStatus> => {
    return get<AdminToolLoadingStatus>("/admin/tool-loading");
  },

  /**
   * 用户自建服务使用情况(谁配置了哪些MCP/A2A、启用状态、最近调用与失败)
   * platform管理员仅可见其绑定平台授权用户的数据。
   */
  listUserServiceUsage: (
    params: ListUserServiceUsageParams
  ): Promise<UserServiceUsageData> => {
    const query = new URLSearchParams();
    query.set("kind", params.kind);
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    if (params.search) query.set("search", params.search);
    if (params.owner_user_id) query.set("owner_user_id", params.owner_user_id);
    return get<UserServiceUsageData>(`/admin/user-services/usage?${query.toString()}`);
  },

  /** 启停用户自建MCP服务(管理员;仅作用于 owner_user_id 非空的服务) */
  setUserMcpServiceEnabled: (
    serverId: string,
    enabled: boolean,
  ): Promise<AdminUserServiceEnabledResult> => {
    return post<AdminUserServiceEnabledResult>(
      `/admin/user-services/mcp-servers/${serverId}/enabled`,
      { enabled },
    );
  },

  /** 启停用户自建A2A服务(管理员;仅作用于 owner_user_id 非空的服务) */
  setUserA2AServiceEnabled: (
    serverId: string,
    enabled: boolean,
  ): Promise<AdminUserServiceEnabledResult> => {
    return post<AdminUserServiceEnabledResult>(
      `/admin/user-services/a2a-servers/${serverId}/enabled`,
      { enabled },
    );
  },

  // ==================== 所有权转移(仅超管) ====================

  /** 转移Bot所有权(仅改属主,配置/版本/ACL/入站凭证不变) */
  transferBot: (botId: string, toUserId: string): Promise<AdminOwnershipTransferResult> => {
    return post<AdminOwnershipTransferResult>(`/admin/bots/${botId}/transfer`, {
      to_user_id: toUserId,
    });
  },

  /** 转移用户自建MCP所有权(配置与密钥不变) */
  transferUserMcpServer: (
    serverName: string,
    toUserId: string,
  ): Promise<AdminOwnershipTransferResult> => {
    return post<AdminOwnershipTransferResult>(
      `/admin/user-services/mcp-servers/${serverName}/transfer`,
      { to_user_id: toUserId },
    );
  },

  /** 转移用户自建A2A所有权(凭证不变) */
  transferUserA2AServer: (
    serverId: string,
    toUserId: string,
  ): Promise<AdminOwnershipTransferResult> => {
    return post<AdminOwnershipTransferResult>(
      `/admin/user-services/a2a-servers/${serverId}/transfer`,
      { to_user_id: toUserId },
    );
  },

  // ==================== 公开技能审核(管理员) ====================

  /** 公开技能审核队列(默认待审) */
  listSkillReviews: (params?: ListSkillReviewsParams): Promise<AdminSkillReviewListData> => {
    const query = new URLSearchParams();
    query.set("review_status", params?.review_status || "pending");
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    return get<AdminSkillReviewListData>(`/admin/skills/reviews?${query.toString()}`);
  },

  /** 审核通过: 技能转公开并对他人可见 */
  approveSkillReview: (skillId: string, reason = ""): Promise<AdminSkillReviewItem> => {
    return post<AdminSkillReviewItem>(`/admin/skills/reviews/${skillId}/approve`, { reason });
  },

  /** 审核驳回: 记录原因并回退为个人技能(原因必填) */
  rejectSkillReview: (skillId: string, reason: string): Promise<AdminSkillReviewItem> => {
    return post<AdminSkillReviewItem>(`/admin/skills/reviews/${skillId}/reject`, { reason });
  },

  // ==================== 孤儿资产(仅超管) ====================

  /** 孤儿资产报告(只读,不删数据) */
  listOrphanAssets: (sampleLimit = 20): Promise<AdminOrphanAssets> => {
    return get<AdminOrphanAssets>(`/admin/assets/orphans?sample_limit=${sampleLimit}`);
  },

  /** 批量归档属主已不存在的个人技能(不删数据,可恢复) */
  archiveOrphanSkills: (): Promise<{ archived: number }> => {
    return post<{ archived: number }>("/admin/assets/orphans/skills/archive");
  },

  /** 获取指定MCP服务的工具列表(懒加载,连接远程MCP服务,含name+description) */
  getMCPServerTools: (serverName: string): Promise<{ tools: McpToolInfo[]; status: string; error?: string }> => {
    return get<{ tools: McpToolInfo[]; status: string; error?: string }>(`/admin/mcp-servers/${serverName}/tools`);
  },

  /** 新增MCP服务配置(需超管权限) */
  createMCPServer: (params: CreateMCPServerParams): Promise<void> => {
    return post<void>("/admin/mcp-servers", params);
  },

  /** 更新MCP服务配置(需超管权限) */
  updateMCPServer: (serverName: string, params: UpdateMCPServerParams): Promise<void> => {
    return put<void>(`/admin/mcp-servers/${serverName}`, params);
  },

  /** 删除MCP服务配置(需超管权限) */
  deleteMCPServer: (serverName: string): Promise<void> => {
    return del<void>(`/admin/mcp-servers/${serverName}`);
  },

  /** 启用/禁用MCP服务 */
  setMCPServerEnabled: (serverName: string, enabled: boolean): Promise<void> => {
    return put<void>(`/admin/mcp-servers/${serverName}/enabled`, { enabled });
  },

  // ==================== A2A配置管理 ====================

  /** A2A服务列表(含分类、平台名、授权用户数) */
  listA2AServers: (params?: {
    page?: number;
    page_size?: number;
    search?: string;
  }): Promise<AdminA2AServerListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    if (params?.search) query.set("search", params.search);
    const qs = query.toString();
    return get<AdminA2AServerListData>(qs ? `/admin/a2a-servers?${qs}` : "/admin/a2a-servers");
  },

  /** 新增A2A服务配置(需超管权限) */
  createA2AServer: (params: CreateA2AServerAdminParams): Promise<void> => {
    return post<void>("/admin/a2a-servers", params);
  },

  /** 更新A2A服务配置(需超管权限) */
  updateA2AServer: (a2aId: string, params: UpdateA2AServerParams): Promise<void> => {
    return put<void>(`/admin/a2a-servers/${a2aId}`, params);
  },

  /** 删除A2A服务配置(需超管权限) */
  deleteA2AServer: (a2aId: string): Promise<void> => {
    return del<void>(`/admin/a2a-servers/${a2aId}`);
  },

  /** 启用/禁用A2A服务 */
  setA2AServerEnabled: (a2aId: string, enabled: boolean): Promise<void> => {
    return put<void>(`/admin/a2a-servers/${a2aId}/enabled`, { enabled });
  },

  // ==================== 权限管理 ====================

  /** 获取用户MCP权限列表(已授权的平台MCP服务名) */
  getUserMcpPermissions: (userId: string): Promise<UserMcpPermissions> => {
    return get<UserMcpPermissions>(`/admin/users/${userId}/mcp-permissions`);
  },

  /** 批量设置用户平台MCP权限(全量覆盖),api_keys为个人密钥增量更新(非空=设置,空串=清除) */
  setUserMcpPermissions: (
    userId: string,
    mcpServerNames: string[],
    apiKeys?: Record<string, string>,
  ): Promise<void> => {
    return put<void>(`/admin/users/${userId}/mcp-permissions`, {
      mcp_server_names: mcpServerNames,
      ...(apiKeys && Object.keys(apiKeys).length > 0 ? { api_keys: apiKeys } : {}),
    });
  },

  /** 获取用户A2A权限列表(已授权的平台A2A服务ID) */
  getUserA2aPermissions: (userId: string): Promise<UserA2aPermissions> => {
    return get<UserA2aPermissions>(`/admin/users/${userId}/a2a-permissions`);
  },

  /** 批量设置用户平台A2A权限(全量覆盖) */
  setUserA2aPermissions: (userId: string, a2aServerIds: string[]): Promise<void> => {
    return put<void>(`/admin/users/${userId}/a2a-permissions`, { a2a_server_ids: a2aServerIds });
  },

  // ==================== 内容治理(M3) ====================

  /** 用户记忆总览(跨用户, 治理视角, 上限500条) */
  listAllMemories: (params?: {
    page?: number;
    page_size?: number;
    active_only?: boolean;
  }): Promise<AdminMemoryListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    if (params?.active_only) query.set("active_only", "true");
    const qs = query.toString();
    return get<AdminMemoryListData>(qs ? `/admin/content/memories?${qs}` : "/admin/content/memories");
  },

  /** 归档用户记忆(软删: 用户侧不再注入/检索) */
  archiveMemory: (memoryId: string): Promise<void> => {
    return post<void>(`/admin/content/memories/${memoryId}/archive`);
  },

  /** 个人技能总览(跨用户, 治理视角) */
  listAllPersonalSkills: (params?: {
    page?: number;
    page_size?: number;
    active_only?: boolean;
  }): Promise<AdminPersonalSkillListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    if (params?.active_only) query.set("active_only", "true");
    const qs = query.toString();
    return get<AdminPersonalSkillListData>(qs ? `/admin/content/skills?${qs}` : "/admin/content/skills");
  },

  /** 归档个人技能(治理处置) */
  archivePersonalSkill: (skillId: string): Promise<void> => {
    return post<void>(`/admin/content/skills/${skillId}/archive`);
  },

  // ==================== 技能管理 ====================

  /** 技能使用统计(按稳定技能ID聚合, 统一技能中心口径) */
  getCatalogSkillUsageStats: (): Promise<{ stats: SkillUsageStatItem[] }> => {
    return get<{ stats: SkillUsageStatItem[] }>("/admin/skills/catalog/usage-stats");
  },

  /** 将历史版本重新发布为当前版本(新增版本, 不覆盖历史) */
  rollbackSystemSkill: (skillId: string, versionId: string): Promise<{ version_no: number }> => {
    return post<{ version_no: number }>(`/skills/${skillId}/rollback/${versionId}`);
  },

  /** 系统技能版本历史(统一技能存储) */
  listSystemSkillVersions: (skillId: string): Promise<{
    skill_id: string;
    versions: Array<{
      version_id: string;
      version_no: number;
      content_hash: string;
      change_note: string;
      review_status: string;
      created_at: string | null;
    }>;
    total: number;
  }> => get(`/admin/skills/${skillId}/versions`),

  /** 系统技能版本详情(含完整SKILL.md) */
  getSystemSkillVersion: (skillId: string, versionId: string): Promise<{
    version_id: string;
    skill_id: string;
    version_no: number;
    content: string;
    content_hash: string;
    change_note: string;
    review_status: string;
    created_at: string | null;
  }> => get(`/admin/skills/${skillId}/versions/${versionId}`),

  /** 发布系统技能(状态published并启用) */
  publishSystemSkill: (skillId: string): Promise<void> => {
    return post<void>(`/admin/skills/${skillId}/publish`);
  },

  /** 技能迁移导入报告(失败条目/数量/摘要) */
  getSkillImportReport: (): Promise<Record<string, unknown>> => {
    return get<Record<string, unknown>>("/admin/skills/import-report");
  },

  // ==================== 桌面端版本管理(AV轮) ====================

  /** 发布历史列表(发布时间倒序) */
  listDesktopReleases: (params?: {
    page?: number;
    page_size?: number;
  }): Promise<AdminDesktopReleaseListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    const qs = query.toString();
    return get<AdminDesktopReleaseListData>(qs ? `/admin/desktop-releases?${qs}` : "/admin/desktop-releases");
  },

  /**
   * 上传EXE新版本(安装包→OSS+发布登记; 版本号x.y.z全局唯一)
   * FormData上传走fetch层uploadTimeout(300s)超时档
   */
  uploadDesktopRelease: (params: {
    file: File;
    version: string;
    notes: string;
  }): Promise<AdminDesktopReleaseItem> => {
    const form = new FormData();
    form.append("file", params.file);
    form.append("version", params.version);
    form.append("notes", params.notes);
    return post<AdminDesktopReleaseItem>("/admin/desktop-releases", form);
  },

  /** 删除发布记录(不删OSS安装包) */
  deleteDesktopRelease: (releaseId: string): Promise<{ deleted: boolean }> => {
    return del<{ deleted: boolean }>(`/admin/desktop-releases/${releaseId}`);
  },

  // ==================== 第三方登录平台配置(超管) ====================

  /** 查询第三方登录平台配置(secret 只返回是否已配置) */
  listIdentityProviders: (): Promise<AdminIdentityProviderListData> => {
    return get<AdminIdentityProviderListData>("/admin/identity-providers");
  },

  /** 新建平台配置(secret 只写不读) */
  createIdentityProvider: (params: {
    code: string;
    display_name: string;
    enabled: boolean;
    sort_order: number;
    icon_url?: string | null;
    client_id: string;
    client_secret: string;
  }): Promise<AdminIdentityProvider> => {
    return post<AdminIdentityProvider>("/admin/identity-providers", params);
  },

  /** 更新平台配置(client_secret 留空表示保持原值) */
  updateIdentityProvider: (
    providerId: string,
    params: {
      display_name: string;
      enabled: boolean;
      sort_order: number;
      icon_url?: string | null;
      client_id: string;
      client_secret?: string;
    }
  ): Promise<AdminIdentityProvider> => {
    return put<AdminIdentityProvider>(`/admin/identity-providers/${providerId}`, params);
  },

  /** 删除平台配置(仍有用户绑定时 409) */
  deleteIdentityProvider: (providerId: string): Promise<{ deleted: boolean }> => {
    return del<{ deleted: boolean }>(`/admin/identity-providers/${providerId}`);
  },

  /** 探测平台 authorize 端点连通性 */
  testIdentityProvider: (providerId: string): Promise<AdminIdentityProviderTestResult> => {
    return post<AdminIdentityProviderTestResult>(`/admin/identity-providers/${providerId}/test`, {});
  },

  // ==================== 组织 / 角色 / 权限 / 计划 ====================

  /** 组织列表(分页 + 关键词 + 状态) */
  listOrganizations: (params?: {
    page?: number;
    page_size?: number;
    search?: string;
    status?: AdminOrganizationStatus;
  }): Promise<AdminOrganizationListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    if (params?.search) query.set("search", params.search);
    if (params?.status) query.set("status", params.status);
    const qs = query.toString();
    return get<AdminOrganizationListData>(qs ? `/admin/organizations?${qs}` : "/admin/organizations");
  },

  /** 新建组织(自动加入属主并授予 owner 角色) */
  createOrganization: (params: CreateOrganizationParams): Promise<AdminOrganization> =>
    post<AdminOrganization>("/admin/organizations", params),

  /** 更新组织(部分更新) */
  updateOrganization: (
    orgId: string,
    params: UpdateOrganizationParams,
  ): Promise<AdminOrganization> => put<AdminOrganization>(`/admin/organizations/${orgId}`, params),

  /** 删除组织(超管专属;级联清理成员/组织角色/授权并清理订阅) */
  deleteOrganization: (orgId: string): Promise<void> =>
    del<void>(`/admin/organizations/${orgId}`),

  /** 组织成员列表(含组织内角色) */
  listOrganizationMembers: (orgId: string): Promise<AdminOrgMemberListData> =>
    get<AdminOrgMemberListData>(`/admin/organizations/${orgId}/members`),

  /** 组织用户列表(组织作用域用户管理) */
  listOrganizationUsers: (orgId: string): Promise<AdminOrgMemberListData> =>
    get<AdminOrgMemberListData>(`/admin/organizations/${orgId}/users`),

  /** 可加入组织的普通用户候选(组织 owner/admin) */
  searchOrganizationCandidates: (
    orgId: string,
    params?: { page?: number; page_size?: number; search?: string; exact?: string },
  ): Promise<AdminOrgUserCandidateListData> => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    if (params?.search) query.set("search", params.search);
    if (params?.exact) query.set("exact", params.exact);
    const qs = query.toString();
    return get<AdminOrgUserCandidateListData>(
      qs
        ? `/admin/organizations/${orgId}/candidates?${qs}`
        : `/admin/organizations/${orgId}/candidates`,
    );
  },

  /** 组织详情(组织作用域) */
  getOrganization: (orgId: string): Promise<AdminOrganization> =>
    get<AdminOrganization>(`/admin/organizations/${orgId}`),

  /** 组织角色列表 */
  listOrganizationRoles: (orgId: string): Promise<AdminRoleListData> =>
    get<AdminRoleListData>(`/admin/organizations/${orgId}/roles`),

  /** 组织权限目录 */
  listOrganizationPermissions: (orgId: string): Promise<AdminPermissionListData> =>
    get<AdminPermissionListData>(`/admin/organizations/${orgId}/permissions`),

  /** 组织角色权限目录（平台作用域，按 admin.permissions.org.read 判定） */
  listOrganizationRolePermissions: (): Promise<AdminPermissionListData> =>
    get<AdminPermissionListData>("/admin/permissions/organization"),

  /** 新建组织角色 */
  createOrganizationRole: (orgId: string, params: CreateRoleParams): Promise<AdminRole> =>
    post<AdminRole>(`/admin/organizations/${orgId}/roles`, params),

  /** 更新组织角色 */
  updateOrganizationRole: (
    orgId: string,
    roleId: string,
    params: UpdateRoleParams,
  ): Promise<AdminRole> =>
    put<AdminRole>(`/admin/organizations/${orgId}/roles/${roleId}`, params),

  /** 删除组织角色 */
  deleteOrganizationRole: (orgId: string, roleId: string): Promise<void> =>
    del<void>(`/admin/organizations/${orgId}/roles/${roleId}`),

  /** 添加组织用户并授予组织角色 */
  addOrganizationUser: (
    orgId: string,
    params: { user_id: string; role_ids: string[] },
  ): Promise<AdminOrgMember> =>
    post<AdminOrgMember>(`/admin/organizations/${orgId}/users`, params),

  /** 覆盖组织用户角色 */
  updateOrganizationUser: (
    orgId: string,
    userId: string,
    roleIds: string[],
  ): Promise<AdminOrgMember> =>
    put<AdminOrgMember>(`/admin/organizations/${orgId}/users/${userId}`, { role_ids: roleIds }),

  /** 移除组织用户 */
  removeOrganizationUser: (orgId: string, userId: string): Promise<void> =>
    del<void>(`/admin/organizations/${orgId}/users/${userId}`),

  /** 添加组织成员并授予组织内角色 */
  addOrganizationMember: (
    orgId: string,
    params: { user_id: string; role_ids: string[] },
  ): Promise<AdminOrgMember> =>
    post<AdminOrgMember>(`/admin/organizations/${orgId}/members`, params),

  /** 移除组织成员(同时撤销其组织内角色) */
  removeOrganizationMember: (orgId: string, userId: string): Promise<void> =>
    del<void>(`/admin/organizations/${orgId}/members/${userId}`),

  /** 分配组织订阅(组织订阅优先于用户订阅) */
  assignOrganizationSubscription: (
    orgId: string,
    params: AssignSubscriptionParams,
  ): Promise<AdminSubscription> =>
    put<AdminSubscription>(`/admin/organizations/${orgId}/subscription`, params),

  /** 权限码目录(只读,按分类分组) */
  listPermissions: (): Promise<AdminPermissionListData> =>
    get<AdminPermissionListData>("/admin/permissions"),

  /** 角色列表(scope=organization 返回组织角色与系统模板；platform 返回平台身份角色) */
  listRoles: (orgId?: string | null, scope?: 'organization' | 'platform'): Promise<AdminRoleListData> => {
    const query = new URLSearchParams();
    if (orgId) query.set("org_id", orgId);
    if (scope) query.set("scope", scope);
    const qs = query.toString();
    return get<AdminRoleListData>(qs ? `/admin/roles?${qs}` : "/admin/roles");
  },

  /** 新建组织角色 */
  createRole: (params: CreateRoleParams): Promise<AdminRole> =>
    post<AdminRole>("/admin/roles", params),

  /** 更新角色(权限码传入时全量覆盖) */
  updateRole: (roleId: string, params: UpdateRoleParams): Promise<AdminRole> =>
    put<AdminRole>(`/admin/roles/${roleId}`, params),

  /** 删除组织角色(仍被授予时 409) */
  deleteRole: (roleId: string): Promise<void> => del<void>(`/admin/roles/${roleId}`),

  /** 覆盖用户在指定作用域内的角色授予 */
  setUserRoles: (
    userId: string,
    params: { org_id?: string | null; role_ids: string[] },
  ): Promise<AdminEffectiveAccess> =>
    put<AdminEffectiveAccess>(`/admin/users/${userId}/roles`, params),

  /** 有效访问预览(只读,不参与鉴权) */
  getEffectiveAccess: (userId: string, orgId?: string | null): Promise<AdminEffectiveAccess> => {
    const query = new URLSearchParams();
    if (orgId) query.set("org_id", orgId);
    const qs = query.toString();
    return get<AdminEffectiveAccess>(
      qs ? `/admin/users/${userId}/effective-access?${qs}` : `/admin/users/${userId}/effective-access`,
    );
  },

  /** 计划列表(含权益) */
  listPlans: (): Promise<AdminPlanListData> => get<AdminPlanListData>("/admin/plans"),

  /** 新建计划(类别仅 personal/organization) */
  createPlan: (params: CreatePlanParams): Promise<AdminPlan> =>
    post<AdminPlan>("/admin/plans", params),

  /** 更新计划(权益传入时全量覆盖) */
  updatePlan: (planKey: string, params: UpdatePlanParams): Promise<AdminPlan> =>
    put<AdminPlan>(`/admin/plans/${planKey}`, params),

  /** 删除计划(默认计划或存在订阅记录时不可删除) */
  deletePlan: (planKey: string): Promise<void> =>
    del<void>(`/admin/plans/${planKey}`),

  /** 管理员发放额度 */
  grantPlanCredits: (
    planKey: string,
    params: GrantCreditsParams,
  ): Promise<CreditGrantResult> =>
    post<CreditGrantResult>(`/admin/plans/${planKey}/credits`, params),

  /** 查询主体在指定计划下的额度 */
  listPlanCredits: (
    planKey: string,
    ownerType: "user" | "org",
    ownerId: string,
  ): Promise<CreditGrantListData> => {
    const query = new URLSearchParams({ owner_type: ownerType, owner_id: ownerId });
    return get<CreditGrantListData>(`/admin/plans/${planKey}/credits?${query.toString()}`);
  },

  /** 管理员调整额度(正数发放/负数回收) */
  adjustCredits: (params: AdjustCreditsParams): Promise<CreditGrantResult> =>
    post<CreditGrantResult>("/admin/credits/adjust", params),

  /** 读取积分定价配置 */
  getCreditPricing: (): Promise<CreditPricing> =>
    get<CreditPricing>("/admin/credits/pricing"),

  /** 保存积分定价配置 */
  updateCreditPricing: (params: CreditPricing): Promise<CreditPricing> =>
    put<CreditPricing>("/admin/credits/pricing", params),

  /** 分配用户订阅 */
  assignUserSubscription: (
    userId: string,
    params: AssignSubscriptionParams,
  ): Promise<AdminSubscription> =>
    put<AdminSubscription>(`/admin/users/${userId}/subscription`, params),

  /** 取消用户当前生效套餐（需 billing.plan.manage） */
  cancelUserSubscription: (userId: string): Promise<AdminCancelSubscriptionResult> =>
    del<AdminCancelSubscriptionResult>(`/admin/users/${userId}/subscription`),
};
