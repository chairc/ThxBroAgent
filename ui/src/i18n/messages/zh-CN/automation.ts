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
 * 自动化任务文案(zh-CN 译文)
 *
 * 文案逐字复制改造前的中文字面量, 保证关闭态输出与现状一致。
 */
export const automation = {
  // 通用操作
  'automation.common.operationFailed': '操作失败',
  'automation.common.deleteSuccess': '删除成功',
  'automation.common.deleteFailed': '删除失败',
  'automation.common.edit': '编辑',
  'automation.common.submitting': '提交中...',
  'automation.common.deleting': '删除中...',
  'automation.common.triggerFailed': '触发失败',
  'automation.common.createFailed': '创建失败',

  // 执行状态
  'automation.status.success': '成功',
  'automation.status.failed': '失败',
  'automation.status.waiting': '等待中',
  'automation.status.running': '执行中',

  // 筛选
  'automation.filter.statusAll': '全部状态',
  'automation.filter.all': '全部',
  'automation.trigger.manual': '手动',
  'automation.trigger.auto': '自动',

  // 调度描述
  'automation.schedule.once': '一次性 {time}',
  'automation.schedule.onceNoTime': '一次性(未设置时间)',
  'automation.schedule.daily': '每天 {time}',
  'automation.schedule.weekly': '每{days} {time}',
  'automation.schedule.weeklyNoDays': '每周(未设置星期)',
  'automation.schedule.monthly': '每月{day}日 {time}',
  'automation.schedule.monthlyNoDay': '每月(未设置日期)',
  'automation.schedule.cron': 'cron: {expression}',
  'automation.schedule.cronUnset': '(未设置)',
  'automation.schedule.webhook': '外部事件触发(Webhook)',
  'automation.schedule.mcpEvent': 'MCP服务事件({name})',
  'automation.schedule.mcpUnbound': '未绑定服务',
  'automation.schedule.unknown': '未知调度',
  'automation.schedule.earlier': '更早',

  // 定时任务表单
  'automation.form.name': '任务名称',
  'automation.form.namePlaceholder': '如: 每日AI新闻简报',
  'automation.form.scheduleType': '触发频率',
  'automation.form.scheduleType.once': '仅一次',
  'automation.form.scheduleType.daily': '每天',
  'automation.form.scheduleType.weekly': '每周',
  'automation.form.scheduleType.monthly': '每月',
  'automation.form.scheduleType.cron': '自定义cron',
  'automation.form.scheduleType.webhook': '外部事件(Webhook)',
  'automation.form.scheduleType.mcpEvent': 'MCP服务事件',
  'automation.form.dayOption': '{day}日',
  'automation.form.mcpServerNamePlaceholder':
    '订阅的MCP服务名(必填, 需与MCP配置中的服务名一致)',
  'automation.form.mcpMethodsPlaceholder':
    '通知方法白名单(逗号分隔, 留空=该服务全部通知)',
  'automation.form.mcpKeywordPlaceholder':
    '载荷关键词过滤(留空=不限制, 不区分大小写)',
  'automation.form.directSessionPlaceholder':
    '直通会话ID(可选): 触发事件注入该既有会话续接, 留空每次新建会话',
  'automation.form.directSessionWebhookNote':
    '保存后任务卡片将展示Webhook入口URL与签名密钥',
  'automation.form.directSessionMcpNote':
    'MCP服务推送的通知命中过滤条件后注入该会话续接',
  'automation.form.directSessionSuffix':
    ';会话ID从会话详情页地址栏获取(sessions/后的一串字符),须为本账号自己的会话',
  'automation.form.quietHours': '静默时段(可选)',
  'automation.form.quietHoursTo': '至',
  'automation.form.quietHoursHint':
    '支持跨零点;该时段内触发的事件跳过并记录为SKIPPED',
  'automation.form.cidrsPlaceholder':
    '来源IP白名单(CIDR, 逗号分隔, 留空=不限制)',
  'automation.form.execEnv': '执行环境',
  'automation.form.execEnv.auto': '云端执行',
  'automation.form.execEnv.localNode': '我的电脑',
  'automation.form.execEnv.localNodeHint':
    '在您的电脑上执行, 需桌面连接器在线(离线时该次执行标记失败)',
  'automation.form.execEnv.cloudHint':
    '云端沙箱执行, 桌面连接器在线时自动附加本机文件能力',
  'automation.form.message': '任务指令',
  'automation.form.messagePlaceholder': '如: 请搜索今天的AI领域新闻并生成一份简报',
  'automation.form.routine': '绑定例程(可选)',
  'automation.form.routineNone': '不绑定(使用下方静态指令)',
  'automation.form.routineSlots': '({count}槽位)',
  'automation.form.routineBoundHint':
    '触发时以例程模板渲染(事件数据/日期填槽), 下方指令作为降级兜底',
  'automation.form.routineUnboundHint': '在「例程」页从成功会话创建可复用模板',
  'automation.form.enabled': '启用此任务',
  'automation.form.editTitle': '编辑定时任务',
  'automation.form.createTitle': '新建定时任务',
  'automation.form.nameRequired': '请填写任务名称',
  'automation.form.messageRequired': '请填写任务指令',
  'automation.form.onceTimeRequired': '一次性任务必须设置执行时间',
  'automation.form.weeklyRequired': '每周任务必须选择星期',
  'automation.form.cronRequired': 'cron任务必须填写cron表达式',
  'automation.form.mcpServerRequired': 'MCP事件任务必须填写订阅的MCP服务名',
  'automation.form.quietHoursRequired': '静默时段需同时设置开始与结束时间',
  'automation.form.updateSuccess': '更新定时任务成功',
  'automation.form.createSuccess': '创建定时任务成功',

  // 执行历史
  'automation.history.searchPlaceholder': '搜索任务名称...',
  'automation.history.total': '共 {count} 条',
  'automation.history.page': '第 {page} / {totalPages} 页 (共 {total} 条)',
  'automation.history.empty': '暂无执行历史',
  'automation.history.emptyHint': '触发定时任务或模板任务后, 执行记录将在此展示',
  'automation.history.loadFailed': '加载执行历史失败',
  'automation.history.alreadyDeleted': '记录已删除',
  'automation.history.unknownTask': '未知任务',
  'automation.history.durationLabel': '耗时 {duration}',
  'automation.history.deleteConfirm':
    '确定删除执行记录「{name}」吗? 此操作不可撤销。',

  // 任务会话执行历史
  'automation.sessionHistory.back': '返回任务列表',
  'automation.sessionHistory.total': '共 {count} 条执行记录',
  'automation.sessionHistory.empty': '暂无执行记录',
  'automation.sessionHistory.emptyHint': '触发任务后, 执行记录将在此展示',
  'automation.sessionHistory.deleteTitle': '确认删除',
  'automation.sessionHistory.deleteConfirm':
    '确定删除此执行记录吗? 此操作不可撤销。',

  // 附件上传
  'automation.uploader.attachmentFallback': '附件{id}',
  'automation.uploader.oversize': '文件超出50MB限制: {names}',
  'automation.uploader.uploadFailed': '上传失败',
  'automation.uploader.fileUploadFailed': '文件「{name}」上传失败: {error}',
  'automation.uploader.uploadSuccess': '成功上传 {count} 个文件',
  'automation.uploader.uploadError': '文件上传过程中发生错误',
  'automation.uploader.unknownSize': '未知大小',

  // 模板任务列表
  'automation.template.loadFailed': '加载模板任务列表失败',
  'automation.template.total': '共 {count} 个模板',
  'automation.template.create': '新建模板',
  'automation.template.empty': '暂无模板任务',
  'automation.template.emptyHint': '将常用指令保存为模板, 改改参数就跑一次',
  'automation.template.attachments': '附件: {count} 个',
  'automation.template.lastTriggered': '最近触发: {time}',
  'automation.template.trigger': '触发',
  'automation.template.deleteConfirm':
    '确定删除模板「{name}」吗? 执行历史将一并删除。',

  // 模板任务触发
  'automation.templateTrigger.title': '触发模板: {name}',
  'automation.templateTrigger.message': '任务指令(可临时修改)',
  'automation.templateTrigger.messageHint': '修改仅对本次执行生效, 不影响模板本身',
  'automation.templateTrigger.attachments': '附件(可临时修改)',
  'automation.templateTrigger.noAttachments': '无附件',
  'automation.templateTrigger.triggering': '触发中...',
  'automation.templateTrigger.confirm': '确认执行',
  'automation.templateTrigger.triggered': '模板已触发, 正在跳转会话页',
  'automation.templateTrigger.noSession': '模板触发但未创建会话',

  // 定时任务列表
  'automation.taskList.loadFailed': '加载定时任务列表失败',
  'automation.taskList.total': '共 {count} 个定时任务',
  'automation.taskList.create': '新建任务',
  'automation.taskList.empty': '暂无定时任务',
  'automation.taskList.emptyHint': '点击右上角「新建任务」创建第一个定时任务',
  'automation.taskList.localBadge': '本机',
  'automation.taskList.disabledBadge': '已停用',
  'automation.taskList.routineBadge': '例程',
  'automation.taskList.webhookUrl': 'Webhook入口:',
  'automation.taskList.webhookSecret': '签名密钥:',
  'automation.taskList.webhookUsage':
    '调用方式: POST以上入口, 头部 X-Webhook-Timestamp=当前unix秒, X-Webhook-Signature=hex(HMAC-SHA256(请求体, 密钥))',
  'automation.taskList.directSession': '直通会话:',
  'automation.taskList.directSessionNote': '(事件注入该会话续接, 不新建会话)',
  'automation.taskList.nextRun': '下次执行: {time}',
  'automation.taskList.lastRun': '上次: {time}',
  'automation.taskList.runNow': '立即执行',
  'automation.taskList.triggering': '正在触发「{name}」...',
  'automation.taskList.triggered': '任务已触发, 正在跳转会话页',
  'automation.taskList.noSession': '任务触发但未创建会话',
  'automation.taskList.enabled': '已启用「{name}」',
  'automation.taskList.disabled': '已停用「{name}」',
  'automation.taskList.deleteConfirm':
    '确定删除定时任务「{name}」吗? 执行历史将一并删除。',

  // 例程列表
  'automation.routine.loadFailed': '加载例程列表失败',
  'automation.routine.total': '共 {count} 个例程',
  'automation.routine.create': '从会话创建',
  'automation.routine.empty': '暂无例程',
  'automation.routine.emptyHint':
    '把一次成功的会话固化为参数化任务模板, 在定时任务中绑定即可复用',
  'automation.routine.slots': '{count}个槽位',
  'automation.routine.bindings': '绑定{count}个任务',
  'automation.routine.sourceSession': '源会话: {id}…',
  'automation.routine.createdAt': '创建: {time}',
  'automation.routine.actionsAria': '例程操作: {name}',
  'automation.routine.enabled': '已启用',
  'automation.routine.disabled': '已停用(绑定任务触发将使用静态指令)',
  'automation.routine.deleteTitle': '删除例程',
  'automation.routine.deleteConfirm': '确定删除例程「{name}」?',
  'automation.routine.deleteBoundNote':
    ' 该例程仍被{count}个定时任务绑定,需先在任务中解除绑定。',
  'automation.routine.deleteFailed': '删除失败(例程可能仍被任务绑定)',

  // 从会话创建例程
  'automation.routineCreate.title': '从会话创建例程',
  'automation.routineCreate.sessionId': '来源会话ID',
  'automation.routineCreate.sessionPlaceholder':
    '从会话详情页地址栏复制(sessions/后的一串字符)',
  'automation.routineCreate.sessionHint':
    '系统读取该会话的成功轨迹, 自动泛化为参数化任务模板(易变值抽为槽位)',
  'automation.routineCreate.name': '例程名称',
  'automation.routineCreate.namePlaceholder': '如: 出库数据日报',
  'automation.routineCreate.sessionRequired': '请填写来源会话ID',
  'automation.routineCreate.nameRequired': '请填写例程名称',
  'automation.routineCreate.success':
    '例程创建成功(可在卡片中查看蒸馏出的模板与槽位)',
  'automation.routineCreate.submitting': '蒸馏中...',

  // 模板任务表单
  'automation.templateForm.editTitle': '编辑模板任务',
  'automation.templateForm.createTitle': '新建模板任务',
  'automation.templateForm.name': '模板名称',
  'automation.templateForm.namePlaceholder': '如: 周报生成模板',
  'automation.templateForm.description': '模板描述(可选)',
  'automation.templateForm.descriptionPlaceholder': '简要描述模板用途',
  'automation.templateForm.message': '预置指令',
  'automation.templateForm.messagePlaceholder':
    '如: 请生成本周工作周报, 包含完成事项和下周计划',
  'automation.templateForm.nameRequired': '请填写模板名称',
  'automation.templateForm.messageRequired': '请填写预置指令',
  'automation.templateForm.updateSuccess': '更新模板任务成功',
  'automation.templateForm.createSuccess': '创建模板任务成功',

  // 管理面板
  'automation.panel.title': '自动化',
  'automation.panel.description': '配置和管理自动化任务, 让系统按计划执行工作流',
  'automation.panel.ariaLabel': '自动化视图',
  'automation.panel.scheduled': '已配置',
  'automation.panel.history': '执行历史',
  'automation.panel.template': '任务模板',
  'automation.panel.routine': '例程',
} as const
