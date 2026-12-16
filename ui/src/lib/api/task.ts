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

import { get, post, del } from "./fetch";
import type {
  ScheduledTask,
  TemplateTask,
  TaskExecution,
  ListScheduledTaskData,
  ListTemplateTaskData,
  ListTaskExecutionData,
  CreateScheduledTaskParams,
  UpdateScheduledTaskParams,
  CreateTemplateTaskParams,
  UpdateTemplateTaskParams,
  TriggerTemplateTaskParams,
  CreateTaskData,
  TriggerTaskData,
  Routine,
  ListRoutineData,
  CreateRoutineFromSessionParams,
  UpdateRoutineParams,
} from "./types";

/**
 * 定时任务模块 API
 */
export const scheduledTaskApi = {
  /** 创建定时任务 */
  create: (params: CreateScheduledTaskParams): Promise<CreateTaskData> => {
    return post<CreateTaskData>("/scheduled-tasks", params);
  },

  /** 我的定时任务列表 */
  list: (): Promise<ListScheduledTaskData> => {
    return get<ListScheduledTaskData>("/scheduled-tasks");
  },

  /** 定时任务详情 */
  get: (taskId: string): Promise<ScheduledTask> => {
    return get<ScheduledTask>(`/scheduled-tasks/${taskId}`);
  },

  /** 更新定时任务 */
  update: (taskId: string, params: UpdateScheduledTaskParams): Promise<ScheduledTask> => {
    return post<ScheduledTask>(`/scheduled-tasks/${taskId}/update`, params);
  },

  /** 启用定时任务 */
  enable: (taskId: string): Promise<void> => {
    return post<void>(`/scheduled-tasks/${taskId}/enable`, {});
  },

  /** 停用定时任务 */
  disable: (taskId: string): Promise<void> => {
    return post<void>(`/scheduled-tasks/${taskId}/disable`, {});
  },

  /** 手动立即执行定时任务 */
  trigger: (taskId: string): Promise<TriggerTaskData> => {
    return post<TriggerTaskData>(`/scheduled-tasks/${taskId}/trigger`, {});
  },

  /** 删除定时任务 */
  delete: (taskId: string): Promise<void> => {
    return post<void>(`/scheduled-tasks/${taskId}/delete`, {});
  },

  /** 该定时任务的执行历史 */
  executions: (taskId: string, limit: number = 50): Promise<ListTaskExecutionData> => {
    return get<ListTaskExecutionData>(`/scheduled-tasks/${taskId}/executions`, { limit });
  },
};

/**
 * 模板任务模块 API
 */
export const templateTaskApi = {
  /** 创建模板任务 */
  create: (params: CreateTemplateTaskParams): Promise<CreateTaskData> => {
    return post<CreateTaskData>("/template-tasks", params);
  },

  /** 我的模板任务列表 */
  list: (): Promise<ListTemplateTaskData> => {
    return get<ListTemplateTaskData>("/template-tasks");
  },

  /** 模板任务详情 */
  get: (taskId: string): Promise<TemplateTask> => {
    return get<TemplateTask>(`/template-tasks/${taskId}`);
  },

  /** 更新模板任务 */
  update: (taskId: string, params: UpdateTemplateTaskParams): Promise<TemplateTask> => {
    return post<TemplateTask>(`/template-tasks/${taskId}/update`, params);
  },

  /** 触发模板任务执行(支持override) */
  trigger: (taskId: string, params: TriggerTemplateTaskParams): Promise<TriggerTaskData> => {
    return post<TriggerTaskData>(`/template-tasks/${taskId}/trigger`, params);
  },

  /** 删除模板任务 */
  delete: (taskId: string): Promise<void> => {
    return post<void>(`/template-tasks/${taskId}/delete`, {});
  },

  /** 该模板任务的执行历史 */
  executions: (taskId: string, limit: number = 50): Promise<ListTaskExecutionData> => {
    return get<ListTaskExecutionData>(`/template-tasks/${taskId}/executions`, { limit });
  },
};

/**
 * Q5例程模块 API(会话轨迹→例程→触发复用)
 */
export const routineApi = {
  /** 从既有会话蒸馏创建例程(LLM泛化为参数化模板,失败降级原文模板) */
  createFromSession: (params: CreateRoutineFromSessionParams): Promise<{ routine_id: string }> => {
    return post<{ routine_id: string }>("/routines/from-session", params);
  },

  /** 我的例程列表 */
  list: (): Promise<ListRoutineData> => {
    return get<ListRoutineData>("/routines");
  },

  /** 例程详情 */
  get: (routineId: string): Promise<Routine> => {
    return get<Routine>(`/routines/${routineId}`);
  },

  /** 更新例程(模板/槽位变更递增version) */
  update: (routineId: string, params: UpdateRoutineParams): Promise<Routine> => {
    return post<Routine>(`/routines/${routineId}/update`, params);
  },

  /** 启用例程 */
  enable: (routineId: string): Promise<void> => {
    return post<void>(`/routines/${routineId}/enable`, {});
  },

  /** 停用例程(绑定任务触发降级静态指令) */
  disable: (routineId: string): Promise<void> => {
    return post<void>(`/routines/${routineId}/disable`, {});
  },

  /** 删除例程(有任务绑定时后端拒绝) */
  delete: (routineId: string): Promise<void> => {
    return del<void>(`/routines/${routineId}`);
  },
};

/**
 * 任务执行历史模块 API
 */
export const taskExecutionApi = {
  /** 全局执行历史(支持task_type/task_id/status/trigger_type/task_name过滤+分页) */
  list: (params?: {
    task_type?: string;
    task_id?: string;
    status?: string;
    trigger_type?: string;
    task_name?: string;
    page?: number;
    page_size?: number;
  }): Promise<ListTaskExecutionData> => {
    return get<ListTaskExecutionData>("/task-executions", params as Record<string, string | number>);
  },

  /** 执行详情 */
  get: (executionId: string): Promise<TaskExecution> => {
    return get<TaskExecution>(`/task-executions/${executionId}`);
  },

  /** 删除执行记录(含归属校验) */
  delete: (executionId: string): Promise<void> => {
    return del<void>(`/task-executions/${executionId}`);
  },
};
