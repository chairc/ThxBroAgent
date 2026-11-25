import { get, post } from "./fetch";
import type {
  Project,
  ListProjectData,
  CreateProjectParams,
  CreateProjectData,
  AssignSessionParams,
} from "./types";

/**
 * 项目模块 API
 *
 * 项目是"对话(会话)的分组容器": 用户可创建项目并把会话移入其中,
 * 便于按主题归类管理历史任务。
 */
export const projectApi = {
  /**
   * 获取当前用户的项目列表
   */
  listProjects: (): Promise<ListProjectData> => {
    return get<ListProjectData>("/projects");
  },

  /**
   * 创建项目
   */
  createProject: (params: CreateProjectParams): Promise<CreateProjectData> => {
    return post<CreateProjectData>("/projects", params);
  },

  /**
   * 重命名项目
   */
  renameProject: (projectId: string, name: string): Promise<Project> => {
    return post<Project>(`/projects/${projectId}/rename`, { name });
  },

  /**
   * 删除项目(仅解绑会话归属, 不删除会话)
   */
  deleteProject: (projectId: string): Promise<void> => {
    return post<void>(`/projects/${projectId}/delete`, {});
  },

  /**
   * 调整会话归属(把对话移入/移出项目)
   * project_id 传 null 表示移出项目(回到未分组)
   */
  assignSession: (params: AssignSessionParams): Promise<void> => {
    return post<void>("/projects/assign-session", params);
  },
};
