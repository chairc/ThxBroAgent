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
 * 管理端：技能与内容治理(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const adminSkills = {
  'admin.skills.action.refresh': '刷新',
  'admin.skills.action.close': '关闭',

  'admin.skills.pagination.prev': '上一页',
  'admin.skills.pagination.next': '下一页',
  'admin.skills.pagination.page': '第 {page} / {totalPages} 页 (共 {total} 个)',

  'admin.skills.toast.refreshed': '已刷新',
  'admin.skills.common.noDescription': '（无描述）',
  'admin.skills.common.none': '暂无',

  'admin.skills.scope.personal.label': '个人技能',
  'admin.skills.scope.personal.hint': '用户自建与对话沉淀，按属主隔离',
  'admin.skills.scope.system.label': '系统技能',
  'admin.skills.scope.system.hint': '内置能力，全局生效，可启停与调整正文',
  'admin.skills.scope.public.label': '公共技能',
  'admin.skills.scope.public.hint': '面向所有用户共享的技能',
  'admin.skills.scope.workspace.label': '工作空间技能',
  'admin.skills.scope.workspace.hint': '工作空间内共享的技能',

  'admin.skills.source.builtin': '内置',
  'admin.skills.source.userCreated': '自建',
  'admin.skills.source.conversationSummary': '对话沉淀',
  'admin.skills.source.imported': '导入',

  'admin.skills.status.draft': '草稿',
  'admin.skills.status.published': '已发布',
  'admin.skills.status.archived': '已归档',
  'admin.skills.status.enabled': '已启用',
  'admin.skills.status.disabled': '已停用',

  'admin.skills.management.aria.scopeTabs': '技能作用域',
  'admin.skills.management.noReadPermission': '您没有查看技能管理的权限。',
  'admin.skills.management.readonlyHint': '只读模式：可查看技能，无编辑权限。',
  'admin.skills.management.action.importReport': '导入报告',
  'admin.skills.management.searchPlaceholder': '搜索{label}名称/描述/分类',
  'admin.skills.management.empty.noMatch': '未匹配到{label}',
  'admin.skills.management.empty.none': '暂无{label}',
  'admin.skills.management.empty.adjustQuery': '请调整关键词后重试',
  'admin.skills.management.empty.hint': '技能会随创建、导入或对话沉淀自动出现在这里',
  'admin.skills.management.detailTitle': '查看「{name}」详情',
  'admin.skills.management.owner.title': '属主: {owner}',
  'admin.skills.management.owner.short': '属主 {id}',
  'admin.skills.management.usage': '使用{uses}次 · 成功率{rate}%',
  'admin.skills.management.noUsage': 'v{version} · 暂无使用记录',
  'admin.skills.management.action.versions': '版本',
  'admin.skills.management.action.versionsTitle': '版本历史',
  'admin.skills.management.action.edit': '编辑',
  'admin.skills.management.paginationAria': '技能分页',

  'admin.skills.edit.title': '编辑技能 - {name}',
  'admin.skills.edit.loading': '读取技能详情...',
  'admin.skills.edit.description': '描述',
  'admin.skills.edit.category': '分类',
  'admin.skills.edit.keywords': '关键词（逗号分隔）',
  'admin.skills.edit.fileExtensions': '文件扩展名（逗号分隔）',
  'admin.skills.edit.content': 'SKILL.md 正文（Markdown 代码）',
  'admin.skills.edit.preview': '渲染预览',
  'admin.skills.edit.noContent': '（无内容）',
  'admin.skills.edit.metaScope': '作用域: {scope}；',
  'admin.skills.edit.metaOwner': '属主: {owner}；',
  'admin.skills.edit.note': '保存会写入数据库并生成新版本，历史版本可在「版本」中查看与回滚。',
  'admin.skills.edit.saving': '保存中...',
  'admin.skills.edit.toast.descriptionRequired': '描述不能为空',
  'admin.skills.edit.toast.contentRequired': '正文不能为空',
  'admin.skills.edit.toast.saved': '技能「{name}」已更新（保存为新版本）',
  'admin.skills.edit.toast.saveFailed': '保存失败',

  'admin.skills.detail.noContent': '（无正文）',
  'admin.skills.detail.keywords': '关键词：',
  'admin.skills.detail.fileExtensions': '文件扩展名：',
  'admin.skills.detail.owner': '属主：',
  'admin.skills.detail.updatedAt': '更新时间：',
  'admin.skills.detail.contentTitle': '技能正文',
  'admin.skills.detail.assets': '资源清单（{count}）',
  'admin.skills.detail.listSeparator': '、',

  'admin.skills.versions.title': '版本历史 - {name}',
  'admin.skills.versions.empty': '暂无版本记录',
  'admin.skills.versions.viewContent': '查看内容',
  'admin.skills.versions.setCurrent': '设为当前版本',
  'admin.skills.versions.publish': '发布当前技能',
  'admin.skills.versions.toast.loadFailed': '读取版本历史失败',
  'admin.skills.versions.toast.contentFailed': '读取版本内容失败',
  'admin.skills.versions.toast.published': '已发布「{name}」',
  'admin.skills.versions.toast.publishFailed': '发布失败',
  'admin.skills.versions.toast.rolledBack': '已生成新版本 v{version}',
  'admin.skills.versions.toast.rollbackFailed': '回滚失败',

  'admin.skills.report.title': '技能迁移导入报告',
  'admin.skills.report.toast.loadFailed': '读取迁移报告失败',

  'admin.skills.management.toast.loadFailed': '加载技能失败',
  'admin.skills.management.toast.enabled': '已启用「{name}」',
  'admin.skills.management.toast.disabled': '已停用「{name}」',
  'admin.skills.management.toast.actionFailed': '操作失败',
  'admin.skills.management.toast.detailLoadFailed': '读取技能详情失败',

  'admin.skills.review.tab.pending.label': '待审核',
  'admin.skills.review.tab.pending.hint': '属主提交转公开，通过后其他人才可见',
  'admin.skills.review.tab.approved.label': '已通过',
  'admin.skills.review.tab.approved.hint': '已转为公开技能',
  'admin.skills.review.tab.rejected.label': '已驳回',
  'admin.skills.review.tab.rejected.hint': '已回退为个人技能，驳回原因会转达作者',
  'admin.skills.review.status.pending': '待审核',
  'admin.skills.review.status.approved': '已通过',
  'admin.skills.review.status.rejected': '已驳回',
  'admin.skills.review.toast.loadFailed': '加载审核队列失败',
  'admin.skills.review.toast.approved': '「{name}」已通过审核，其他用户现在可见',
  'admin.skills.review.toast.approveFailed': '审核通过失败',
  'admin.skills.review.toast.reasonRequired': '驳回必须填写原因，便于作者修改后重新提交',
  'admin.skills.review.toast.rejected': '已驳回「{name}」，原因已记录并转达作者',
  'admin.skills.review.toast.rejectFailed': '驳回失败',
  'admin.skills.review.empty.pending': '暂无待审核技能',
  'admin.skills.review.empty.records': '暂无{label}记录',
  'admin.skills.review.reason': '审核说明: {reason}',
  'admin.skills.review.action.approve': '通过',
  'admin.skills.review.action.reject': '驳回',
  'admin.skills.review.owner': '属主ID: {owner} · 提交于: {time}',
  'admin.skills.review.paginationAria': '技能审核分页',
  'admin.skills.review.noReadPermission': '您没有查看内容审核的权限。',
  'admin.skills.review.readonlyHint': '只读模式：可查看审核队列，无审核操作权限。',
  'admin.skills.review.reject.title': '驳回「{name}」',
  'admin.skills.review.reject.description':
    '驳回后技能回退为个人技能，原因会原样转达作者，建议说明需要修改的内容。',
  'admin.skills.review.reject.placeholder':
    '驳回原因（必填，例如：描述过于笼统，请补充适用场景与前置条件）',
  'admin.skills.review.reject.submitting': '提交中...',
  'admin.skills.review.reject.confirm': '确认驳回',

  'admin.skills.governance.memoryStatus.active': '生效中',
  'admin.skills.governance.memoryStatus.archived': '已归档',
  'admin.skills.governance.skillStatus.enabled': '生效中',
  'admin.skills.governance.skillStatus.disabled': '已禁用',
  'admin.skills.governance.toast.loadFailed': '加载治理数据失败',
  'admin.skills.governance.toast.memoryArchived': '记忆已归档',
  'admin.skills.governance.toast.skillArchived': '技能已归档',
  'admin.skills.governance.toast.disposeFailed': '处置失败',
  'admin.skills.governance.section.memories': '用户记忆 ({count})',
  'admin.skills.governance.section.skills': '个人技能 ({count})',
  'admin.skills.governance.aria.sections': '内容治理分区',
  'admin.skills.governance.filter.activeOnly': '仅生效中',
  'admin.skills.governance.loading': '加载中…',
  'admin.skills.governance.noReadPermission': '您没有查看内容治理的权限。',
  'admin.skills.governance.readonlyHint': '只读模式：可查看治理内容，无处置权限。',
  'admin.skills.governance.empty.memories': '暂无生效中的用户记忆',
  'admin.skills.governance.empty.skills': '暂无生效中的个人技能',
  'admin.skills.governance.userLine': '用户 {id}… · {source} · {time}',
  'admin.skills.governance.source.manual': '手动添加',
  'admin.skills.governance.action.archive': '归档',
  'admin.skills.governance.confirm.memory':
    '确定归档该记忆吗？归档后该用户的会话将不再注入或检索此内容。',
  'admin.skills.governance.confirm.skill':
    '确定归档该个人技能吗？归档后同名指南不再生效，命中时回退系统技能。',

  'admin.skills.contentReview.tab.skills.label': '技能审核',
  'admin.skills.contentReview.tab.skills.hint':
    '属主提交转公开的技能审核队列, 通过后其他用户才可见',
  'admin.skills.contentReview.aria.tabs': '内容审核分类',
} as const
