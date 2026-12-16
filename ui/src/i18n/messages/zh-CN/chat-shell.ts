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
 * 对话外壳文案(zh-CN 译文)
 */
export const chatShell = {
  // 会话/Worker/成员通用状态
  'chat.status.pending': '准备中',
  'chat.status.running': '执行中',
  'chat.status.waiting': '等待输入',
  'chat.status.completed': '已完成',
  'chat.status.idle': '待命',
  'chat.status.failed': '失败',
  'chat.status.unfinished': '未返回',

  // 会话详情视图
  'chat.detail.thinking': '正在思考中...',
  'chat.detail.sendFailed': '发送消息失败',
  'chat.detail.sendRetry': '发送失败，请重试',
  'chat.detail.noRetryMessage': '未找到可重试的用户消息',
  'chat.detail.retryFailed': '重试失败，请稍后再试',
  'chat.detail.restartFailed': '重新发起失败，请稍后再试',
  'chat.detail.stopped': '任务已停止',
  'chat.detail.interrupted': '该对话已打断',
  'chat.detail.stopFailed': '停止任务失败',
  'chat.detail.renameFailed': '重命名失败，请重试',
  'chat.detail.renamed': '已重命名',
  'chat.detail.forkCreated': '分叉任务已创建',
  'chat.detail.unknownError': '未知错误',
  'chat.detail.forkFailed': '分叉任务失败: {message}',
  'chat.detail.busyHint': '任务进行中：可「排到之后」或「新建会话」',
  'chat.detail.loadFailed': '加载失败',
  'chat.detail.networkError': '网络连接失败，请检查网络设置',
  'chat.detail.relogin': '重新登录',
  'chat.detail.sessionNotFound': '未找到该任务',
  'chat.detail.empty': '暂无对话记录',
  'chat.detail.emptyHint': '在下方输入任务或提问，开始新的对话',
  'chat.detail.readOnly': '只读模式 - 超管查看他人会话,不可发送消息或停止任务',
  'chat.detail.scrollToBottom': '回到底部',
  'chat.detail.preparingEnv': '正在准备运行环境...',
  'chat.detail.resumePrompt': '从上次中断处继续，不要重复已完成的工作。',

  // 执行过程总折叠条
  'chat.processGroup.title': '执行过程',
  'chat.processGroup.replies': '{count}条中间回复',
  'chat.processGroup.steps': '{count}步',

  // Worker 并行子任务面板
  'chat.worker.title': 'Worker 并行子任务',
  'chat.worker.summary': 'Worker 并行子任务 {completed}/{total} 完成',
  'chat.worker.progress': '{completed} / {total} 完成',

  // 运行中继续派活
  'chat.dispatch.queued': '已排到当前任务之后',
  'chat.dispatch.startedNew': '已在新任务中开始',
  'chat.dispatch.failed': '派活失败，请重试',
  'chat.dispatch.running': '任务进行中',
  'chat.dispatch.queue': '排到之后',
  'chat.dispatch.newSession': '新建会话',
  'chat.dispatch.queueHint': '当前任务结束后按顺序执行。',
  'chat.dispatch.newSessionHint': '在新会话中立即开始，当前任务不受影响。',
  'chat.dispatch.queuePlaceholder': '描述要接着完成的目标…',
  'chat.dispatch.newSessionPlaceholder': '描述要在新会话中完成的目标…',
  'chat.dispatch.submitting': '提交中…',
  'chat.dispatch.queueSubmit': '排队',
  'chat.dispatch.createAndStart': '创建并开始',

  // 群 Bot 协作面板
  'chat.group.title': '群 Bot 协作',
  'chat.group.role.coordinator': '协调者',
  'chat.group.role.member': '成员',
  'chat.group.failureReason': '失败原因',
  'chat.group.failureFallback': '该 Bot 执行失败，但未返回具体原因',

  // 交付凭据卡
  'chat.evidence.kind.step': '步骤',
  'chat.evidence.kind.tool': '工具',
  'chat.evidence.kind.file': '文件',
  'chat.evidence.kind.blocker': '未收口',
  'chat.evidence.summary': '交付摘要：{summary}',
  'chat.evidence.hint': '可核对后再决定是否收工',
  'chat.evidence.steps': '计划步骤：完成 {completed} / 共 {total}',
  'chat.evidence.files': '交付文件：{total} 个（已就绪 {synced}）',
  'chat.evidence.filesPending': '交付文件：{total} 个（已就绪 {synced}，同步中 {pending}）',
  'chat.evidence.toolsFailed': '工具调用：{total} 次，其中失败 {failed} 次',
  'chat.evidence.tools': '工具调用：{total} 次，无失败',
  'chat.evidence.blockers': '未收口项：{count} 项（见下方完成核对）',
  'chat.evidence.groupCount': '{label}：{count} / {total}',
  'chat.evidence.truncated': '单类最多展开 {limit} 条，其余请在时间线中查看',

  // 工具活动状态(事件流中的一行提示)
  'chat.tool.readingFile': '正在读取文件 {path}',
  'chat.tool.readingFileGeneric': '正在读取文件',
  'chat.tool.writingFile': '正在写入文件 {path}',
  'chat.tool.writingFileGeneric': '正在写入文件',
  'chat.tool.replacingFile': '正在替换文件内容 {path}',
  'chat.tool.replacingFileGeneric': '正在替换文件内容',
  'chat.tool.searchingInFile': '正在在文件中搜索 {path}',
  'chat.tool.searchingInFileGeneric': '正在在文件中搜索',
  'chat.tool.findingFiles': '正在查找文件 {path}',
  'chat.tool.findingFilesGeneric': '正在查找文件',
  'chat.tool.listingDir': '正在列出目录 {path}',
  'chat.tool.listingDirGeneric': '正在列出目录',
  'chat.tool.visitingFile': '正在访问文件 {path}',
  'chat.tool.visitingFileGeneric': '正在访问文件',
  'chat.tool.visitingDir': '正在访问目录 {path}',
  'chat.tool.viewingPage': '正在查看当前页面',
  'chat.tool.openingPage': '正在打开页面 {url}',
  'chat.tool.openingPageGeneric': '正在打开页面',
  'chat.tool.restartingBrowser': '正在重启浏览器并打开 {url}',
  'chat.tool.restartingBrowserGeneric': '正在重启浏览器',
  'chat.tool.clicking': '正在点击页面元素',
  'chat.tool.typing': '正在输入内容',
  'chat.tool.movingMouse': '正在移动鼠标',
  'chat.tool.pressingKey': '正在按键 {key}',
  'chat.tool.pressingKeyGeneric': '正在按键',
  'chat.tool.selectingOption': '正在选择下拉选项',
  'chat.tool.scrollingUp': '正在向上滚动页面',
  'chat.tool.scrollingDown': '正在向下滚动页面',
  'chat.tool.consoleExec': '正在执行控制台脚本',
  'chat.tool.consoleView': '正在查看控制台输出',
  'chat.tool.usingBrowser': '正在使用浏览器访问页面',
  'chat.tool.searching': '正在搜索 {query}',
  'chat.tool.searchingGeneric': '正在搜索',
  'chat.tool.researching': '正在深度研究 {query}',
  'chat.tool.researchingGeneric': '正在深度研究',
  'chat.tool.executingCommand': '正在执行命令 {command}',
  'chat.tool.executingCommandGeneric': '正在执行命令',
  'chat.tool.viewingCommandOutput': '正在查看命令输出',
  'chat.tool.waitingForCommand': '正在等待命令完成',
  'chat.tool.commandInput': '正在向命令输入内容',
  'chat.tool.killingProcess': '正在终止进程',
  'chat.tool.fetchingAgents': '正在获取远程 Agent 列表',
  'chat.tool.callingAgent': '正在调用远程 Agent：{query}',
  'chat.tool.callingAgentGeneric': '正在调用远程 Agent',
  'chat.tool.delegatingAgents': '正在并行委派 {count} 个远程 Agent 任务',
  'chat.tool.delegatingAgentsGeneric': '正在并行委派远程 Agent',
  'chat.tool.callingAgentShort': '正在调用 Agent',
  'chat.tool.searchingKb': '正在检索知识库：{query}',
  'chat.tool.searchingKbGeneric': '正在检索知识库',
  'chat.tool.listingKb': '正在获取知识库列表',
  'chat.tool.visitingKb': '正在访问知识库',
  'chat.tool.searchingMcp': '正在搜索 MCP 工具：{query}',
  'chat.tool.searchingMcpGeneric': '正在搜索 MCP 工具',
  'chat.tool.mcpToolDetail': '正在查看 MCP 工具详情：{name}',
  'chat.tool.mcpToolDetailGeneric': '正在查看 MCP 工具详情',
  'chat.tool.mcpCall': '正在通过 MCP 服务执行 {name} 操作',
  'chat.tool.mcpCallGeneric': '正在通过 MCP 服务执行操作',
  'chat.tool.generic': '正在执行操作',
} as const
