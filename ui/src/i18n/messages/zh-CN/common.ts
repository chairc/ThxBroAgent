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
 * 应用描述等通用文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const common = {
  'common.appDescription':
    '这是一个行动引擎，它超越了答案的范畴，可以执行任务、自动化工作流程，并扩展您的能力。',
  'common.switchLanguage': '切换语言',
  'common.retry': '重试',
  'common.loading': '加载中...',
  'common.save': '保存',
  'common.create': '创建',
  'common.rename': '重命名',
  'common.delete': '删除',
  'common.confirmDelete': '确认删除',
  'common.cancel': '取消',
  'common.confirm': '确认',
  'common.today': '今天',
  'common.yesterday': '昨天',
  'common.justNow': '刚刚',
  'common.minutesAgo': '{count}分钟前',
  'common.hoursAgo': '{count}小时前',
  'common.daysAgo': '{count}天前',
  'common.weeksAgo': '{count}周前',
  'common.weekday.sun': '周日',
  'common.weekday.mon': '周一',
  'common.weekday.tue': '周二',
  'common.weekday.wed': '周三',
  'common.weekday.thu': '周四',
  'common.weekday.fri': '周五',
  'common.weekday.sat': '周六',
  'common.duration.seconds': '{value}秒',
  'common.duration.minutesSeconds': '{minutes}分{seconds}秒',
  'common.duration.minutes': '{minutes}分钟',
  'common.duration.hoursMinutes': '{hours}小时{minutes}分',
  'common.duration.hours': '{hours}小时',
  'common.toolFallback': '工具',
  'common.runningTool': '正在执行 {name}',
  'common.approval.auto': '自动放行',
  'common.approval.confirm': '逐条审批',
  'common.approval.readonly': '只读',
  'common.approval.default': '默认',
  'common.suggested.selfIntro':
    '请介绍下你自己，具备哪些核心能力，能够帮我处理哪些工作，在办公场景下我们要怎么合作。',
  'common.suggested.mcp':
    '你有哪些mcp，你可以通过这些mcp为我做些什么，我能通过这些mcp分析得到哪些数据辅助我的生产决策？',
  'common.home.greeting': '您好，我是{app}',
  'common.home.subtitle': '我可以帮您完成各种任务，也能自动执行工作流。今天想让我为您做些什么？',
  'common.pagination.ariaLabel': '分页导航',
  'common.pagination.total': '共 {total} 条',
  'common.pagination.pageSize': '每页',
  'common.pagination.pageSizeOption': '{count} 条',
  'common.pagination.page': '第 {page} / {totalPages} 页',
  'common.pagination.prev': '上一页',
  'common.pagination.next': '下一页',
  'common.pagination.jumpLabel': '跳转页码',
  'common.pagination.go': '跳转',
} as const
