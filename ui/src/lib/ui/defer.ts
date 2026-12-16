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
 * 把任务推迟到当前 effect 同步阶段之后执行
 *
 * `react-hooks/set-state-in-effect` 要求 effect 内不得同步 setState：加载函数即便以
 * `await` 开头，直接调用仍会被判定为同步级联渲染。推迟到微任务后，首帧渲染完成再
 * 发起请求，用户可见行为与直接调用一致。
 *
 * Args:
 *   task: 待执行任务，可以是返回 Promise 的加载函数
 */
export function deferTask(task: () => void | Promise<void>): void {
  void Promise.resolve().then(task)
}
