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
 * 纯逻辑层标签表文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const libMessages = {
  'lib.wait.phase.preparing': '准备中',
  'lib.wait.phase.planning': '规划中',
  'lib.wait.phase.executing': '执行中',
  'lib.wait.phase.waitingInput': '等待中',
  'lib.wait.phase.idle': '已完成',
  'lib.wait.action.preparing': '正在准备运行环境',
  'lib.wait.action.planning': '正在拆解任务',
  'lib.wait.action.idle': '本轮已完成',
  'lib.wait.action.waitingAsync': '正在等待 {count} 个后台任务返回结果',
  'lib.wait.action.waitingAnswer': '等待你回答问题',
  'lib.wait.action.waitingConfirm': '等待你确认或补充信息',
  'lib.wait.action.executing': '正在执行：{description}',
  'lib.wait.action.preparingStep': '正在准备第一步',
  'lib.wait.waitingOn.asyncTasks': '后台任务：{names}',
  'lib.wait.waitingOn.asyncTasksEmpty': '后台任务',
  'lib.wait.waitingOn.answer': '待回答：{text}',
  'lib.wait.waitingOn.reply': '你的回复',
  'lib.wait.listSeparator': '、',
  'lib.sync.syncing': '同步中',
  'lib.sync.syncingTitle': '正在上传到存储,完成后可下载',
  'lib.sync.pending': '待重试',
  'lib.sync.pendingTitle': '上传暂未成功,系统将自动重试',
  'lib.sync.lost': '已丢失',
  'lib.sync.lostTitle': '文件已随环境回收,无法恢复',
  'lib.sync.lostTitleWithError': '文件已随环境回收: {error}',
  'lib.sync.failed': '同步失败',
  'lib.sync.failedTitle': '上传失败',
  'lib.group.reason.mentioned': '你 @ 了它，本轮由它处理',
  'lib.group.reason.dispatched': '由协调者分派任务',
  'lib.group.reason.replied': '本轮参与了回复',
  'lib.group.reason.dispatchedPending': '由协调者分派任务，等待返回',
  'lib.group.reason.mentionedNoResult': '你 @ 了它，但本轮没有返回结果',
  'lib.group.reason.idle': '本轮未参与',
  'lib.group.error.unfinished': '会话已结束，但没有收到该 Bot 的结果',
  'lib.group.summary.done': '本轮协作已完成',
  'lib.group.summary.pending': '还有 {count} 个 Bot 未返回，仍在执行',
  'lib.group.summary.failed': '{count} 个 Bot 执行失败',
  'lib.group.summary.unfinished': '{count} 个 Bot 未返回结果',
  'lib.group.summary.noDispatch': '本轮尚未分派给具体 Bot',
  'lib.delivery.stepFallback': '步骤 {index}',
  'lib.delivery.summary.steps': '完成 {completed}/{total} 步',
  'lib.delivery.summary.files': '{count} 个产物',
  'lib.delivery.summary.toolFailures': '{count} 次工具失败',
  'lib.delivery.summary.blockers': '{count} 项未收口',
  'lib.botConfig.numberRequired': '{label}必须是数字',
  'lib.botConfig.nonNegative': '{label}必须为非负数',
  'lib.botConfig.integerRequired': '{label}必须为整数',
  'lib.botConfig.canaryRange': '{label}必须在 0-{max} 之间',
  'lib.botConfig.inheritCanary': '执行模式为“继承”时不能单独设置灰度比例（否则无法判定中断语义）',
  'lib.botConfig.priceWithoutLimit': '仅设置单价而不设置任何上限时预算不会生效，请补充单次或会话上限',
  'lib.botConfig.ruleMissingMatch': '第 {index} 条审批规则缺少匹配模式',
  'lib.botConfig.ruleMatchTooLong': '第 {index} 条审批规则匹配模式超过 128 字符',
  'lib.botConfig.ruleInvalidEffect': '第 {index} 条审批规则效果非法',
  'lib.botConfig.ruleDuplicate':
    '审批规则匹配模式“{match}”重复（{previous} / {current}），无法判定生效顺序',
  'lib.botConfig.inheritLabel': '继承自全局',
  'lib.botConfig.unsetLabel': '未设置',
  'lib.botConfig.inheritWithValue': '{label}（{value}）',
  'lib.botConfig.label.canary': '灰度比例',
  'lib.botConfig.label.perTurnTokens': '单次 token 上限',
  'lib.botConfig.label.perTurnCost': '单次成本上限',
  'lib.botConfig.label.sessionTokens': '会话 token 上限',
  'lib.botConfig.label.sessionCost': '会话成本上限',
  'lib.botConfig.label.inputPrice': '输入单价',
  'lib.botConfig.label.outputPrice': '输出单价',
  'lib.taskLedger.loadFailed': '加载任务状态失败',
  'lib.sessionRun.running': '执行中',
  'lib.sessionRun.waiting': '等待你',
  'lib.sessionRun.done': '已完成',
  'lib.sessionStatus.running': '执行中',
  'lib.sessionStatus.pending': '准备中',
  'lib.sessionStatus.waiting': '等待你',
  'lib.sessionStatus.completed': '已完成',
  'lib.sessionStatus.failed': '失败',
  'lib.taskType.scheduled': '定时',
  'lib.taskType.template': '模板',
  'lib.taskType.manual': '手动创建',
  'lib.taskType.worker': '子任务',
  'lib.taskType.bot': 'Bot 委派',
  'lib.taskType.automation': '自动化',
  'lib.taskType.fork': '分叉',
} as const
