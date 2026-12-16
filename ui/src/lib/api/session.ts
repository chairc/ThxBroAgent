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

import { get, post, createSSEStream, parseSSEStream } from "./fetch";
import { resolveClientLocale } from "@/i18n/client";
import { translate } from "@/i18n/translate";
import type {
  Session,
  SessionDetail,
  SessionsData,
  WorkersData,
  CreateSessionParams,
  BatchDeleteSessionsParams,
  BatchDeleteSessionsData,
  ChatParams,
  LocalNodeInfo,
  SessionFile,
  ViewFileParams,
  ViewShellParams,
  SSEEventData,
  SSEEventHandler,
  ReplayView,
} from "./types";

/**
 * 会话列表流式更新回调
 */
type SessionsStreamCallback = (sessions: Session[]) => void;

/**
 * 会话模块 API
 */
export const sessionApi = {
  /**
   * 获取会话列表
   */
  getSessions: (): Promise<SessionsData> => {
    return get<SessionsData>("/sessions");
  },

  /**
   * 获取会话的Worker派生会话列表(S1 Coordinator-Worker)
   */
  getWorkers: (sessionId: string): Promise<WorkersData> => {
    return get<WorkersData>(`/sessions/${sessionId}/workers`);
  },

  /**
   * 创建新会话
   */
  createSession: (params?: CreateSessionParams): Promise<Session> => {
    return post<Session>("/sessions", params || {});
  },

  /**
   * 流式订阅会话列表更新（SSE）
   *
   * 通过 /sessions/stream 端点建立 SSE 长连接，
   * 服务端定期推送完整的会话列表数据。
   *
   * 使用 AbortController 管理连接生命周期，调用返回的清理函数
   * 可以彻底中止底层 fetch 连接，避免连接泄漏。
   *
   * @param onSessions 每次收到新会话列表时的回调
   * @param onError    连接异常或流结束时的回调（可用于触发重连）
   * @returns 清理函数，调用后会彻底关闭连接
   */
  streamSessions: (
    onSessions: SessionsStreamCallback,
    onError?: (error: Error) => void
  ): (() => void) => {
    const controller = new AbortController();

    const startStream = async () => {
      try {
        const stream = await createSSEStream("/sessions/stream", {}, {
          signal: controller.signal,
        });

        await parseSSEStream(
          stream,
          (messageEvent) => {
            if (controller.signal.aborted) return;

            const data =
              typeof messageEvent.data === "string"
                ? JSON.parse(messageEvent.data)
                : messageEvent.data;

            // 服务端事件格式: event: sessions  data: { sessions: [...] }
            // 注意：部分事件可能没有 event: 行，此时 type 默认为 "message"
            // 因此只校验数据结构，不强制要求 type === "sessions"
            if (data?.sessions && Array.isArray(data.sessions)) {
              onSessions(data.sessions as Session[]);
            }
          },
          (error) => {
            if (!controller.signal.aborted && onError) {
              onError(error);
            }
          }
        );

        // 流正常结束（服务端关闭连接），通知上层以便重连
        if (!controller.signal.aborted && onError) {
          onError(new Error(translate(resolveClientLocale(), "errors.sseStreamEnded")));
        }
      } catch (error) {
        if (!controller.signal.aborted && onError) {
          onError(
            error instanceof Error ? error : new Error(translate(resolveClientLocale(), "errors.sseConnectFailed"))
          );
        }
      }
    };

    startStream();

    // 返回清理函数：通过 abort 彻底中止底层 fetch 连接
    return () => {
      controller.abort();
    };
  },

  /**
   * 获取会话详情
   */
  getSession: (sessionId: string): Promise<Session> => {
    return get<Session>(`/sessions/${sessionId}`);
  },

  /**
   * 获取会话详情（含事件列表，与 chat 流式响应格式一致）
   * 若后端在 GET /sessions/:id 中返回 events 字段则一并返回
   */
  getSessionDetail: (sessionId: string): Promise<SessionDetail> => {
    return get<SessionDetail>(`/sessions/${sessionId}`);
  },

  /**
   * 查询当前用户本地节点状态(W2: 会话工作空间/权限下拉数据源)
   */
  getLocalNode: (): Promise<LocalNodeInfo> => {
    return get<LocalNodeInfo>("/sessions/local-node");
  },

  /**
   * 请求本地节点授权新目录(AE: 节点面板确认后加入授权并热更新)
   */
  requestLocalNodeDir: (dir: string, sessionId?: string): Promise<{ requested: boolean; reason?: string }> => {
    return post("/sessions/local-node/request-dir", { dir, session_id: sessionId || "" });
  },

  /**
   * 发起聊天请求（SSE 流式）
   * @param sessionId 会话 ID
   * @param params 聊天参数
   * @param onEvent 事件处理器
   * @param onError 错误处理器
   * @param onComment SSE comment帧回调(保活指示),前端据此重置超时计时器
   * @returns 清理函数
   */
  chat: (
    sessionId: string,
    params: ChatParams,
    onEvent: SSEEventHandler,
    onError?: (error: Error) => void,
    onComment?: () => void
  ): (() => void) => {
    const controller = new AbortController();

    const startStream = async () => {
      try {
        const stream = await createSSEStream(
          `/sessions/${sessionId}/chat`,
          params,
          {
            signal: controller.signal,
            // 流式连接需要很长时间，设置为 5 分钟超时
            timeout: 5 * 60 * 1000
          }
        );

        await parseSSEStream(
          stream,
          (messageEvent) => {
            if (controller.signal.aborted) return;

            // messageEvent.data 已经在 parseSSEStream 中解析为对象
            const data =
              typeof messageEvent.data === "string"
                ? JSON.parse(messageEvent.data)
                : messageEvent.data;

            onEvent({
              type: messageEvent.type as SSEEventData["type"],
              data,
            } as SSEEventData);
          },
          (error) => {
            if (!controller.signal.aborted && onError) {
              onError(error);
            }
          },
          // P5.1: SSE comment帧(ping)回调,用于重置前端无事件超时计时器
          onComment
        );

        // 流正常结束（服务端关闭连接），通知上层以便重连或状态恢复
        if (!controller.signal.aborted && onError) {
          onError(new Error("SSE_STREAM_END"));
        }
      } catch (error) {
        // 忽略 AbortError，这是正常的连接中止
        if (error instanceof Error && error.name === 'AbortError') {
          return;
        }
        if (!controller.signal.aborted && onError) {
          onError(
            error instanceof Error ? error : new Error(translate(resolveClientLocale(), "errors.chatStreamStartFailed"))
          );
        }
      }
    };

    startStream();

    // 返回清理函数：通过 AbortController 中止连接
    return () => {
      controller.abort();
    };
  },

  /**
   * 停止会话
   */
  stopSession: (sessionId: string): Promise<void> => {
    return post<void>(`/sessions/${sessionId}/stop`, {});
  },

  /**
   * 删除会话
   */
  deleteSession: (sessionId: string): Promise<void> => {
    return post<void>(`/sessions/${sessionId}/delete`, {});
  },

  /**
   * 批量删除会话(按自动化任务id删除关联会话)
   */
  batchDeleteSessions: (params: BatchDeleteSessionsParams): Promise<BatchDeleteSessionsData> => {
    return post<BatchDeleteSessionsData>(`/sessions/batch-delete`, params);
  },

  /**
   * 修改会话标题
   */
  updateTitle: (sessionId: string, title: string): Promise<void> => {
    return post<void>(`/sessions/${sessionId}/update-title`, { title });
  },

  /**
   * 设置会话挂载的知识库(空列表=全部启用库)
   *
   * 检索工具按该白名单收敛召回范围, 会话内可自由挂载/取消挂载。
   */
  updateKnowledge: (sessionId: string, kbIds: string[]): Promise<void> => {
    return post<void>(`/sessions/${sessionId}/knowledge`, { kb_ids: kbIds });
  },

  /**
   * 从指定事件锚点分叉会话(S2轨迹回放与分叉)
   *
   * 锚点支持语义值"@last_user_message"(重跑最后一轮,服务端解析);
   * resume_message 非空时分叉后立即后台续跑。
   */
  forkSession: (
    sessionId: string,
    params: {
      before_event_id: string;
      title?: string;
      resume_message?: string;
    }
  ): Promise<{ session_id: string }> => {
    return post<{ session_id: string }>(`/sessions/${sessionId}/fork`, params);
  },

  /**
   * 获取会话复盘聚合视图(S2: 轮次→步骤→工具调用聚合,管理端审计)
   */
  getReplayView: (sessionId: string): Promise<ReplayView> => {
    return get<ReplayView>(`/sessions/${sessionId}/replay-view`);
  },

  /**
   * 清除未读消息数
   */
  clearUnreadMessageCount: (sessionId: string): Promise<void> => {
    return post<void>(
      `/sessions/${sessionId}/clear-unread-message-count`,
      {}
    );
  },

  /**
   * 获取会话文件列表
   */
  getSessionFiles: (sessionId: string): Promise<SessionFile[]> => {
    return get<SessionFile[]>(`/sessions/${sessionId}/files`);
  },

  /**
   * 查看沙箱文件内容
   */
  viewFile: (
    sessionId: string,
    params: ViewFileParams
  ): Promise<{ content: string; [key: string]: unknown }> => {
    return post<{ content: string; [key: string]: unknown }>(
      `/sessions/${sessionId}/file`,
      params
    );
  },

  /**
   * 查看 Shell 输出
   */
  viewShell: (
    sessionId: string,
    params: ViewShellParams
  ): Promise<{ output: string; [key: string]: unknown }> => {
    return post<{ output: string; [key: string]: unknown }>(
      `/sessions/${sessionId}/shell`,
      params
    );
  },
};

