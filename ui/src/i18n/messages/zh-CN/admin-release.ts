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
 * 管理端：桌面版本发布、回放与孤立资产(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const adminRelease = {
  'admin.release.title': '桌面端版本管理',
  'admin.release.description':
    '上传 EXE 安装包发布新版本：桌面端启动时自动比对并引导用户下载升级',
  'admin.release.noReadPermission': '您没有查看桌面端发布记录的权限。',
  'admin.release.readonlyHint': '只读模式：可查看发布记录，无发布或删除权限。',
  'admin.release.action.refresh': '刷新',

  'admin.release.toast.refreshed': '已刷新',
  'admin.release.toast.loadFailed': '加载发布历史失败',
  'admin.release.toast.published': '版本 {version} 发布成功，桌面端下次启动时将提示升级',
  'admin.release.toast.publishFailed': '发布失败',
  'admin.release.toast.deleted': '已删除版本 {version} 的发布记录',
  'admin.release.toast.deleteFailed': '删除失败',

  'admin.release.upload.sectionTitle': '发布新版本',
  'admin.release.upload.versionPlaceholder': '版本号（与安装包一致，如 0.3.24）',
  'admin.release.upload.fileLabel': '安装包',
  'admin.release.upload.fileEmpty': '选择 .exe 文件（未选择）',
  'admin.release.upload.notesPlaceholder': '发布说明（升级引导时展示给用户，可留空）',
  'admin.release.upload.uploading': '上传中…',
  'admin.release.upload.submit': '发布版本',
  'admin.release.upload.versionInvalid': '版本号格式须为 x.y.z 三段数字（如 0.3.24）',
  'admin.release.upload.fileRequired': '请选择 EXE 安装包文件',
  'admin.release.upload.fileTypeInvalid': '仅支持上传 .exe 安装包',

  'admin.release.history.title': '发布历史',
  'admin.release.history.emptyTitle': '尚未发布任何版本',
  'admin.release.history.emptyHint': '上传 EXE 安装包后，桌面端用户将收到升级引导',
  'admin.release.history.col.version': '版本',
  'admin.release.history.col.file': '安装包',
  'admin.release.history.col.size': '大小',
  'admin.release.history.col.notes': '发布说明',
  'admin.release.history.col.publishedAt': '发布时间',
  'admin.release.history.col.actions': '操作',
  'admin.release.history.latest': '最新',

  'admin.release.delete.confirm':
    '确定删除版本 {version} 的发布记录吗？删除后桌面端不再提示该版本升级（OSS 安装包保留）。',

  'admin.release.replay.noUserMessage': '(无用户消息摘要)',
  'admin.release.replay.roundMeta': '{duration}s · {events} 事件 · {tools} 工具',
  'admin.release.replay.planMeta': '计划「{title}」· {count} 步骤',
  'admin.release.replay.stepFallback': '步骤 {id}',
  'admin.release.replay.roundTools': '轮次级工具',
  'admin.release.replay.thinking': '思考轮 ×{count}',
  'admin.release.replay.heartbeat': '心跳 ×{count}',
  'admin.release.replay.asyncWait': '异步等待 ×{count}',
  'admin.release.replay.loadFailed': '加载复盘视图失败',
  'admin.release.replay.loading': '加载复盘视图...',
  'admin.release.replay.summary': '共 {events} 事件 / {rounds} 轮',
  'admin.release.replay.preamble': '前置 {count}',
  'admin.release.replay.completenessAnomaly': '完整率异常: {grouped}/{total}',
  'admin.release.replay.empty': '该会话暂无对话轮次',

  'admin.release.orphan.title': '孤儿资产报告',
  'admin.release.orphan.noReadPermission': '您没有查看孤儿资产的权限。',
  'admin.release.orphan.readonlyHint': '只读模式：可查看孤儿资产，无归档处置权限。',
  'admin.release.orphan.description':
    '盘点属主已不存在的资产，共 {count} 项；本页只读，不会自动删除任何数据。',
  'admin.release.orphan.action.archive': '归档孤儿技能',
  'admin.release.orphan.itemCount': '{count} 个',
  'admin.release.orphan.group.skills.label': '个人技能',
  'admin.release.orphan.group.skills.hint':
    '属主用户已不存在；可批量归档（不删数据，可恢复）',
  'admin.release.orphan.group.bots.label': 'Bot',
  'admin.release.orphan.group.bots.hint': '属主已不存在；需人工决定转移或归档',
  'admin.release.orphan.group.mcp.label': '自建 MCP',
  'admin.release.orphan.group.mcp.hint': '属主已不存在；配置与密钥仍在，建议转移或删除',
  'admin.release.orphan.group.a2a.label': '自建 A2A',
  'admin.release.orphan.group.a2a.hint': '属主已不存在；凭证仍在，建议转移或删除',
  'admin.release.orphan.group.bindings.label': '会话-Bot 绑定',
  'admin.release.orphan.group.bindings.hint':
    '绑定的 Bot 已删除；会话仍可打开，仅绑定失效',
  'admin.release.orphan.toast.loadFailed': '加载孤儿资产报告失败',
  'admin.release.orphan.toast.archived': '已归档 {count} 个孤儿技能',
  'admin.release.orphan.toast.archiveFailed': '归档孤儿技能失败',
  'admin.release.orphan.archive.confirm':
    '将归档 {count} 个属主已不存在的个人技能。归档为软删除，数据保留且可恢复。',
  'admin.release.orphan.archive.confirmText': '确认归档',
} as const
