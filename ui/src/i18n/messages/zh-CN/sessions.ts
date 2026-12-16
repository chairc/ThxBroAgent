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
 * 会话列表、删除/重命名提示与终局通知文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const sessions = {
  'sessions.rename.success': '已重命名为「{title}」',
  'sessions.rename.failed': '重命名失败，请重试',
  'sessions.rename.title': '重命名任务',
  'sessions.rename.description': '仅修改列表与标题栏的展示名称，不影响任务内容。',
  'sessions.rename.inputAria': '任务名称',
  'sessions.rename.placeholder': '请输入任务名称',
  'sessions.rename.saving': '保存中...',
  'sessions.delete.title': '要删除任务信息吗？',
  'sessions.delete.description':
    '删除任务信息后，该任务下的所有聊天记录将被永远删除，无法找回，所上传的文件与生成文件均无法查看&下载。',
  'sessions.delete.deleting': '删除中...',
  'sessions.untitled': '新任务',
  'sessions.item.noMessages': '暂无消息',
  'sessions.item.unreadDot': '有未读消息',
  'sessions.item.moveToProject': '移入项目',
  'sessions.item.moveOut': '移出项目',
  'sessions.item.taskCount': '{count}次',
  'sessions.delete.success': '已删除任务「{title}」',
  'sessions.delete.failed': '删除任务「{title}」失败，请重试',
  'sessions.scheduled.defaultName': '定时任务',
  'sessions.taskDelete.success': '已删除定时任务「{name}」的所有会话',
  'sessions.taskDelete.failed': '删除定时任务「{name}」会话失败，请重试',
  'sessions.taskDelete.title': '要删除该定时任务的所有会话吗？',
  'sessions.taskDelete.description':
    '删除后，该定时任务下的所有执行记录和聊天记录将被永远删除，无法找回。',
  'sessions.move.success': '已移入项目「{name}」',
  'sessions.move.removed': '已移出项目',
  'sessions.move.failed': '调整对话归属失败，请重试',
  'sessions.loadFailed': '加载失败',
  'sessions.empty.project': '该项目暂无对话',
  'sessions.empty': '暂无任务',
  'sessions.queued.position': '已排到当前任务之后（第 {position} 位）',
  'sessions.queued': '已排到当前任务之后',
  'sessions.notify.task': '任务',
  'sessions.notify.completed': '{title} · 已完成',
  'sessions.notify.error': '{title} · 执行出现问题',
  'sessions.notify.completedBody': '点击查看结果',
  'sessions.notify.errorBody': '点击查看详情并重试',
  'sessions.streamError': '流式响应异常',
  'sessions.header.newTask': '新建任务',
  'sessions.header.editTitle': '点击修改标题',
  'sessions.header.untitled': '未命名任务',
  'sessions.header.fork': '分叉任务',
  'sessions.header.forkTitle': '分叉任务：从最后一轮之前创建新任务重跑',
  'sessions.header.openRemote': '打开远程桌面',
  'sessions.header.filesTitle': '此任务中的所有文件',
  'sessions.header.noFiles': '暂无文件',
  'sessions.header.uploadedFiles': '我上传的文件 ({count})',
  'sessions.header.processFiles': '过程文件 ({count})',
  'sessions.header.downloadFile': '下载 {filename}',
  'sessions.header.notDownloadable': '{filename} 不可下载',
  'sessions.header.downloaded': '已下载「{filename}」',
  'sessions.header.downloadFailed': '下载失败',
  'sessions.header.downloadFileFailed': '下载「{filename}」失败: {msg}',
  'sessions.fork.title': '分叉任务',
  'sessions.fork.description':
    '将复制最后一轮用户消息之前的全部对话历史生成新任务（最后一轮将被丢弃）， 可用于重跑失败的任务或换个思路再试一次；如需立即执行，填写下方续跑指令。',
  'sessions.fork.resumeAria': '续跑指令(可选)',
  'sessions.fork.resumePlaceholder':
    '续跑指令（可选）：留空则新任务等待你输入，填写则分叉后立即执行',
  'sessions.fork.creating': '分叉中...',
  'sessions.fork.confirm': '创建分叉任务',
  'sessions.projectForm.description': '项目用于归类管理对话, 可在任务列表中把对话移入项目。',
  'sessions.projectForm.nameLabel': '项目名称',
  'sessions.projectForm.namePlaceholder': '请输入项目名称',
  'sessions.projectForm.submitting': '处理中...',
  'sessions.notify.untitled': '未命名任务',
  'sessions.notify.completedInline': '{title} 已完成',
  'sessions.notify.view': '查看',
  'sessions.loadListFailed': '获取会话列表失败',
} as const
