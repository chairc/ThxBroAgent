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
 * 任务总览(账本)文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const tasks = {
  'tasks.origin.backToSource': '回到来源任务',
  'tasks.workers.waiting': '{count} 个等待你',
  'tasks.workers.running': '{count} 个执行中',
  'tasks.workers.allDone': '全部已结束',
  'tasks.workers.summary': '子任务 {completed}/{total} 已结束 · {headline}',
  'tasks.workers.hidden': '另有 {count} 个子任务未展示',
  'tasks.item.newMessages': '{count} 条新消息',
  'tasks.item.waitReason': '等待原因：{reason}',
  'tasks.item.failureSummary': '失败摘要：{summary}',
  'tasks.item.artifacts': '{count} 个产物',
  'tasks.loadFailed': '加载任务总览失败',
  'tasks.page.title': '任务总览',
  'tasks.page.description':
    '跨会话汇总进行中的任务、最近完成与工作产物；点击任意条目回到原会话。',
  'tasks.actions.refresh': '刷新',
  'tasks.loading': '加载中…',
  'tasks.disabled': '任务总览未启用（TASK_LEDGER_ENABLED=off）',
  'tasks.empty': '暂无数据',
  'tasks.summary.active': '未结束任务',
  'tasks.summary.waiting': '等待你',
  'tasks.summary.recent': '最近完成',
  'tasks.summary.artifacts': '工作产物',
  'tasks.section.active': '进行中',
  'tasks.section.recent': '最近完成',
  'tasks.section.artifacts': '工作产物',
  'tasks.empty.active': '当前没有运行中的任务',
  'tasks.empty.recent': '还没有已完成的任务',
  'tasks.empty.artifacts': '暂无交付产物',
} as const
