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
 * 文件预览文案(zh-CN 译文)
 */
export const preview = {
  // 文件面板头部与下载
  'preview.header.download': '下载文件',
  'preview.header.close': '关闭',
  'preview.download.success': '已下载「{filename}」',
  'preview.download.failed': '下载失败',
  'preview.download.failedWithDetail': '下载失败: {message}',

  // 不支持预览 / 超出大小限制
  'preview.unsupported.tooLarge': '文件较大，不适合在线预览',
  'preview.unsupported.hint': '暂不支持预览此文件类型',
  'preview.unsupported.downloadHint': '您可以下载文件后查看',
  'preview.unsupported.downloadAction': '下载文件',

  // 加载与渲染错误
  'preview.error.loadFailed': '加载文件内容失败',
  'preview.docx.slowHint': '文档较大，渲染可能需要数秒，请稍候',
  'preview.pptx.slowHint': '演示文稿较大，渲染可能需要数秒，请稍候',
  'preview.docx.renderFailed': '文档渲染失败',
  'preview.pptx.renderFailed': '演示文稿渲染失败',
  'preview.xlsx.emptyWorkbook': '工作簿不含任何工作表',

  // 截断提示
  'preview.xlsx.truncated': '表格共 {total} 行，在线预览仅显示前 {limit} 行，下载可查看完整数据',
  'preview.text.truncated': '文件较大，仅加载前 {limit} KB 内容，下载可查看全文',

  // PDF 预览
  'preview.pdf.truncated': '文档共 {total} 页，在线预览仅显示前 {limit} 页，下载可查看完整内容',
  'preview.pdf.renderFailed': 'PDF渲染失败',
  'preview.pdf.canvasUnsupported': '当前浏览器不支持canvas渲染',

  // 可拖拽面板
  'preview.resizable.handle': '拖拽调整预览面板宽度',

  // 工具预览: 类型描述
  'preview.tool.kind.bash': '终端',
  'preview.tool.kind.browser': '浏览器',
  'preview.tool.kind.search': '搜索',
  'preview.tool.kind.file': '文件',
  'preview.tool.kind.mcp': 'MCP 服务',
  'preview.tool.kind.a2a': 'A2A 智能体',
  'preview.tool.kind.knowledge': '知识库',
  'preview.tool.kind.message': '消息',
  'preview.tool.kind.deepResearch': '深度研究',
  'preview.tool.kind.default': '工具',
  'preview.jumpToLatest': '跳转实时',

  // 工具预览: 各子面板
  'preview.shell.waiting': '等待命令输出...',
  'preview.browser.screenshotAlt': '浏览器截图',
  'preview.browser.running': '正在执行浏览器操作...',
  'preview.browser.waitingScreenshot': '等待页面截图...',
  'preview.browser.fullscreen': '全屏查看远程桌面',
  'preview.search.summary': '搜索“{query}”的结果 · 共 {count} 条',
  'preview.search.empty': '暂无搜索结果',
  'preview.file.waiting': '等待文件内容...',
  'preview.tool.name': '名称：',
  'preview.tool.function': '函数：',
  'preview.tool.args': '参数：',
  'preview.tool.result': '执行结果',
  'preview.tool.waitingResult': '等待执行结果...',
  'preview.mcp.info': '工具信息',
  'preview.mcp.images': '返回图片({count})',
  'preview.mcp.imageAlt': 'MCP返回图片{index}',
  'preview.a2a.info': 'Agent 调用信息',
  'preview.a2a.tool': '工具：',
  'preview.a2a.instruction': '指令：',

  // 深度研究预览
  'preview.research.unknownSource': '未知来源',
  'preview.research.count': '{count} 条',
  'preview.research.title': '深度研究',
  'preview.research.waiting': '等待深度研究结果...',
  'preview.research.topic': '研究主题',
  'preview.research.sources': '来源：{count} 个',
  'preview.research.insights': '洞察：{count} 条',
  'preview.research.empty': '未获取到有效研究洞察',
  'preview.research.keyFindings': '核心发现',
  'preview.research.additionalFindings': '补充发现',
  'preview.research.supplementary': '参考信息',
  'preview.research.followUps': '未探索的后续查询',

  // 工具预览面板头部
  'preview.header.machine': '{app} 的电脑',
  'preview.header.openVnc': '打开远程桌面',
  'preview.header.closePreview': '关闭预览',
  'preview.header.using': '{app} 正在使用',
} as const
