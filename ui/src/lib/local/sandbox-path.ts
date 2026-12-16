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
 * 沙箱路径展示净化
 *
 * 会话5d1d1967反馈: 计划步骤描述中的沙箱绝对路径(/home/ubuntu/upload/xxx)对用户不友好。
 * 用户视角下沙箱主目录即"根",统一剥离主目录前缀还原为相对路径(upload/xxx、workspace/xxx)。
 *
 * 纯展示层处理: 不改动后端计划/事件数据,执行侧仍使用原始绝对路径;
 * 与后端提示词约束(planner步骤描述相对路径规范)构成双层防御——
 * 提示词管源头,此处兜底历史计划与LLM未遵守的场景。
 */

/** 沙箱主目录绝对前缀(带尾斜杠形态,统一剥离) */
const SANDBOX_HOME_PREFIXES = ['/home/ubuntu/', '/home/user/', '/root/'] as const

/** 沙箱主目录本身(无尾斜杠,单独出现时映射为~) */
const SANDBOX_HOME_BARE = ['/home/ubuntu', '/home/user', '/root'] as const

/**
 * 净化文本中的沙箱绝对路径,用于用户界面展示
 *
 * 示例:
 *   '/home/ubuntu/upload/data.xlsx'          → 'upload/data.xlsx'
 *   '解压 /home/ubuntu/upload/归档.zip 到...'  → '解压 upload/归档.zip 到...'
 *   '文件位于 /home/ubuntu/workspace'          → '文件位于 workspace'
 *   'cd /home/ubuntu && ls'                   → 'cd ~ && ls'
 */
export function sanitizeSandboxPathDisplay(text: string | null | undefined): string {
  if (!text) return ''
  let result: string = text
  for (const prefix of SANDBOX_HOME_PREFIXES) {
    result = result.split(prefix).join('')
  }
  for (const home of SANDBOX_HOME_BARE) {
    result = result.split(home).join('~')
  }
  return result
}
