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

/**
 * 顺序批量执行器
 *
 * 管理端批量操作逐个提交，避免并发写放大；
 * 单个失败不中断后续，返回成功与失败明细供界面汇总。
 */

/** 批量执行结果 */
export type BatchResult<T> = {
  succeeded: T[]
  failed: { item: T; error: unknown }[]
}

/**
 * 顺序执行批量动作
 *
 * Args:
 *   items: 待处理项
 *   action: 单项动作（返回 Promise）
 *
 * Returns:
 *   成功项与失败项（失败项附带原始错误）
 */
export async function runSequential<T>(
  items: readonly T[],
  action: (item: T) => Promise<unknown>,
): Promise<BatchResult<T>> {
  const result: BatchResult<T> = { succeeded: [], failed: [] }
  for (const item of items) {
    try {
      await action(item)
      result.succeeded.push(item)
    } catch (error) {
      result.failed.push({ item, error })
    }
  }
  return result
}
