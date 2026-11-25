import { del, get } from "./fetch";

/** 排队条目(仅 pending 状态, 不含完整正文) */
export type QueuedItemView = {
  id: string;
  position: number;
  status: "queued" | "claimed" | "running";
  preview: string;
  created_at: string;
  attempts: number;
};

export type SessionQueueView = {
  enabled: boolean;
  limits: { per_session?: number; per_user?: number };
  items: QueuedItemView[];
};

/** P1-3 同会话排队: 状态查询与取消(开关关闭时后端恒返回 404) */
export const sessionQueueApi = {
  get: (sessionId: string): Promise<SessionQueueView> =>
    get<SessionQueueView>(`/sessions/${sessionId}/queue`),
  cancelItem: (sessionId: string, itemId: string): Promise<void> =>
    del<void>(`/sessions/${sessionId}/queue/${itemId}`),
};
