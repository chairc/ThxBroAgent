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
 * 技能中心文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const skills = {
  'skills.manager.title': '技能中心',
  'skills.manager.description':
    '统一管理可复用任务方法：搜索、安装、收藏、创建与上传技能包；编辑会产生新版本，历史可回滚。',
  'skills.manager.loading': '加载中…',
  'skills.manager.loadMore': '加载更多…',
  'skills.manager.loadedAll': '已加载全部 {count} 个技能',
  'skills.manager.emptyAll': '暂无匹配技能。',
  'skills.manager.emptyCategory': '该分类暂无技能。',
  'skills.manager.disabled': '已停用',
  'skills.manager.stats': '{installs} 安装 · {favorites} 收藏 · {uses} 次使用',
  'skills.manager.updatedAt': '更新于 {time}',
  'skills.manager.searchPlaceholder': '搜索技能名称/描述/分类',

  'skills.manager.tab.all': '全部技能',
  'skills.manager.tab.created': '我创建的',
  'skills.manager.tab.installed': '已安装',
  'skills.manager.tab.favorites': '已收藏',

  'skills.manager.source.builtin': '系统内置',
  'skills.manager.source.userCreated': '用户创建',
  'skills.manager.source.conversationSummary': '对话提炼',
  'skills.manager.source.imported': '导入',

  'skills.manager.scope.system': '系统',
  'skills.manager.scope.personal': '个人',
  'skills.manager.scope.public': '公开',
  'skills.manager.scope.workspace': '工作区',

  'skills.manager.reviewStatus.draft': '未提交审核',
  'skills.manager.reviewStatus.pending': '审核中',
  'skills.manager.reviewStatus.approved': '已通过',
  'skills.manager.reviewStatus.rejected': '已驳回',

  'skills.manager.action.uploadPackage': '上传技能包',
  'skills.manager.action.newSkill': '新建技能',
  'skills.manager.action.detail': '详情',
  'skills.manager.action.install': '安装',
  'skills.manager.action.uninstall': '卸载',
  'skills.manager.action.edit': '编辑',
  'skills.manager.favorite.add': '收藏',
  'skills.manager.favorite.remove': '取消收藏',

  'skills.manager.toast.loadFailed': '加载技能失败',
  'skills.manager.toast.detailLoadFailed': '读取技能详情失败',
  'skills.manager.toast.installed': '已安装「{name}」',
  'skills.manager.toast.uninstalled': '已卸载「{name}」',
  'skills.manager.toast.actionFailed': '操作失败',
  'skills.manager.toast.invalidName': '技能名仅限小写字母/数字/连字符，且以字母或数字开头',
  'skills.manager.toast.descriptionRequired': '请填写一句话描述（60字符内）',
  'skills.manager.toast.contentRequired': '请填写技能正文（操作指南）',
  'skills.manager.toast.created': '技能已创建',
  'skills.manager.toast.savedNewVersion': '已保存并生成新版本',
  'skills.manager.toast.saveFailed': '保存失败',
  'skills.manager.toast.archived': '技能已归档',
  'skills.manager.toast.deleteFailed': '删除失败',
  'skills.manager.toast.reviewSubmitted': '已提交审核，管理员通过后其他人可见；审核期间仅你可见',
  'skills.manager.toast.reviewSubmitFailed': '提交审核失败',
  'skills.manager.toast.packageParseFailed': '技能包解析失败',
  'skills.manager.toast.packageSaved': '技能包已保存（未执行其中脚本）',
  'skills.manager.toast.versionLoadFailed': '读取版本失败',
  'skills.manager.toast.rollbackSuccess': '已回滚并生成新版本',
  'skills.manager.toast.rollbackFailed': '回滚失败',

  'skills.manager.detail.publicReview': '公开审核：',
  'skills.manager.detail.rejectReason': '驳回原因：{reason}',
  'skills.manager.detail.hint.pending': '已提交，等待管理员审核；通过前仅你可见，请勿重复提交。',
  'skills.manager.detail.hint.approved': '已通过审核，其他用户可见。',
  'skills.manager.detail.hint.rejected': '按驳回原因修改后可重新提交审核。',
  'skills.manager.detail.hint.draft': '当前仅你可见；提交审核通过后其他用户可见。',
  'skills.manager.detail.reviewSubmit': '提交公开审核',
  'skills.manager.detail.currentContent': '当前正文',
  'skills.manager.detail.noContent': '（无正文）',
  'skills.manager.detail.assets': '资源清单',
  'skills.manager.detail.versionHistory': '版本历史',
  'skills.manager.detail.viewContent': '查看内容',
  'skills.manager.detail.rollbackTo': '回滚到此版本',
  'skills.manager.detail.close': '关闭',

  'skills.manager.form.titleEdit': '编辑技能（新增版本）',
  'skills.manager.form.namePlaceholder': '技能名（小写字母/数字/连字符）',
  'skills.manager.form.descriptionPlaceholder': '一句话描述（60字符内）',
  'skills.manager.form.categoryPlaceholder': '分类（可选）',
  'skills.manager.form.tagsPlaceholder': '标签，逗号分隔（可选）',
  'skills.manager.form.contentPlaceholder':
    '技能正文（Markdown 操作指南：目标 / 前置条件 / 步骤 / 注意事项）',
  'skills.manager.form.quotaHint':
    '个人技能上限 5 个；达到上限时请先归档不再使用的技能，或联系超级管理员调整配额。',
  'skills.manager.form.saving': '保存中…',
  'skills.manager.form.saveNewVersion': '保存并生成新版本',
  'skills.manager.form.saveSkill': '保存技能',

  'skills.manager.upload.pickZip': '选择 ZIP',
  'skills.manager.upload.pickDirectory': '选择技能目录',
  'skills.manager.upload.hint':
    '技能包需包含 SKILL.md，资源放在 scripts/、references/、assets/、templates/、examples/ 下。 仅保存与审核，不自动执行脚本。',
  'skills.manager.upload.parsing': '解析中…',
  'skills.manager.upload.name': '技能名：',
  'skills.manager.upload.description': '描述：',
  'skills.manager.upload.assetCount': '资源 {count} 个',
  'skills.manager.upload.confirm': '确认保存',

  'skills.manager.delete.title': '确认删除',
  'skills.manager.delete.description':
    '确定删除技能 {name} 吗？ 删除为软删除/归档，历史版本与调用统计会保留。',

  'skills.manager.review.confirm': '提交审核',
  'skills.manager.review.description':
    '技能 {name} 将转为公开技能并进入管理员审核。 审核通过后其他用户可见；审核期间仅你可见，请勿重复提交。',
} as const
