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
