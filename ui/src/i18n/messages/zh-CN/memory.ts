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
 * 我的记忆文案(zh-CN 译文)
 */
export const memory = {
  'memory.title': '我的记忆',
  'memory.description':
    '跨会话记住您的偏好与事实：会话启动时自动注入，也可由智能体在对话中随时沉淀与检索。',
  'memory.contentPlaceholder': '一句话陈述，如：偏好中文简洁回复；报表交付优先用 Markdown',
  'memory.saving': '保存中…',
  'memory.submit': '保存记忆',
  'memory.loading': '加载中…',
  'memory.empty': '暂无记忆。可在对话中让智能体记住您的偏好，或使用上方表单手动添加。',
  'memory.emptyFiltered': '当前筛选下暂无记忆。',
  'memory.projectFilter.label': '按项目筛选',
  'memory.projectFilter.all': '全部',
  'memory.projectFilter.shared': '共享',
  'memory.projectTag': '项目：{name}',
  'memory.source.session': '对话沉淀',
  'memory.source.manual': '手动添加',
  'memory.delete.description': '确定删除该记忆吗？删除后新会话将不再注入此内容。',
  'memory.category.preference': '偏好',
  'memory.category.preferenceDesc': '表达/流程/工具习惯',
  'memory.category.fact': '事实',
  'memory.category.factDesc': '身份/环境/稳定约束',
  'memory.category.project': '项目',
  'memory.category.projectDesc': '长期项目关键背景',
  'memory.toast.loadFailed': '加载记忆失败',
  'memory.toast.contentRequired': '记忆内容不能为空',
  'memory.toast.created': '记忆已保存',
  'memory.toast.saveFailed': '保存失败',
  'memory.toast.deleted': '记忆已删除',
  'memory.toast.deleteFailed': '删除失败',
} as const
