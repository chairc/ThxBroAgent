import { get } from "./fetch";
import type { TaskLedgerData, TaskLedgerParams } from "./types";

/**
 * 任务账本 API(助理层P0)
 *
 * 只读聚合: 进行中 / 最近完成 / 工作产物。
 * 后端开关 TASK_LEDGER_ENABLED 关闭时返回 404, 由调用方展示"未启用"。
 */
export const taskLedgerApi = {
    /** 获取当前用户的任务账本 */
    getLedger: (params?: TaskLedgerParams): Promise<TaskLedgerData> => {
        const query: Record<string, string | number> = {};
        if (params?.recent !== undefined) query.recent = params.recent;
        if (params?.artifacts !== undefined) query.artifacts = params.artifacts;
        return get<TaskLedgerData>("/tasks/ledger", query);
    },
};
