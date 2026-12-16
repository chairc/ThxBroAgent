// Copyright 2026 ThxBro Contributors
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
 * 文件预览文案
 */
export const preview = {
  // 文件面板头部与下载
  'preview.header.download': 'Download file',
  'preview.header.close': 'Close',
  'preview.download.success': 'Downloaded "{filename}"',
  'preview.download.failed': 'Download failed',
  'preview.download.failedWithDetail': 'Download failed: {message}',

  // 不支持预览 / 超出大小限制
  'preview.unsupported.tooLarge': 'This file is too large for online preview',
  'preview.unsupported.hint': 'Previewing this file type is not supported yet',
  'preview.unsupported.downloadHint': 'You can download the file to view it',
  'preview.unsupported.downloadAction': 'Download file',

  // 加载与渲染错误
  'preview.error.loadFailed': 'Failed to load file content',
  'preview.docx.slowHint': 'This document is large; rendering may take a few seconds. Please wait.',
  'preview.pptx.slowHint':
    'This presentation is large; rendering may take a few seconds. Please wait.',
  'preview.docx.renderFailed': 'Failed to render the document',
  'preview.pptx.renderFailed': 'Failed to render the presentation',
  'preview.xlsx.emptyWorkbook': 'The workbook contains no worksheets',

  // 截断提示
  'preview.xlsx.truncated':
    'This sheet has {total} rows. Only the first {limit} rows are shown online; download to view all data',
  'preview.text.truncated':
    'This file is large. Only the first {limit} KB is loaded; download to view the full content',

  // PDF 预览
  'preview.pdf.truncated':
    'This document has {total} pages. Only the first {limit} pages are shown online; download to view the full content',
  'preview.pdf.renderFailed': 'Failed to render the PDF',
  'preview.pdf.canvasUnsupported': 'This browser does not support canvas rendering',

  // 可拖拽面板
  'preview.resizable.handle': 'Resize preview panel',

  // 工具预览: 类型描述
  'preview.tool.kind.bash': 'Terminal',
  'preview.tool.kind.browser': 'Browser',
  'preview.tool.kind.search': 'Search',
  'preview.tool.kind.file': 'File',
  'preview.tool.kind.mcp': 'MCP service',
  'preview.tool.kind.a2a': 'A2A agent',
  'preview.tool.kind.knowledge': 'Knowledge base',
  'preview.tool.kind.message': 'Messages',
  'preview.tool.kind.deepResearch': 'Deep research',
  'preview.tool.kind.default': 'Tool',
  'preview.jumpToLatest': 'Jump to live',

  // 工具预览: 各子面板
  'preview.shell.waiting': 'Waiting for command output...',
  'preview.browser.screenshotAlt': 'Browser screenshot',
  'preview.browser.running': 'Running browser actions...',
  'preview.browser.waitingScreenshot': 'Waiting for page screenshot...',
  'preview.browser.fullscreen': 'View the remote desktop in fullscreen',
  'preview.search.summary': 'Results for "{query}" · {count} total',
  'preview.search.empty': 'No search results',
  'preview.file.waiting': 'Waiting for file content...',
  'preview.tool.name': 'Name:',
  'preview.tool.function': 'Function:',
  'preview.tool.args': 'Arguments:',
  'preview.tool.result': 'Execution result',
  'preview.tool.waitingResult': 'Waiting for execution result...',
  'preview.mcp.info': 'Tool information',
  'preview.mcp.images': 'Returned images ({count})',
  'preview.mcp.imageAlt': 'MCP returned image {index}',
  'preview.a2a.info': 'Agent call information',
  'preview.a2a.tool': 'Tool:',
  'preview.a2a.instruction': 'Instruction:',

  // 深度研究预览
  'preview.research.unknownSource': 'Unknown source',
  'preview.research.count': '{count} items',
  'preview.research.title': 'Deep research',
  'preview.research.waiting': 'Waiting for deep research results...',
  'preview.research.topic': 'Research topic',
  'preview.research.sources': 'Sources: {count}',
  'preview.research.insights': 'Insights: {count}',
  'preview.research.empty': 'No valid research insights found',
  'preview.research.keyFindings': 'Key findings',
  'preview.research.additionalFindings': 'Additional findings',
  'preview.research.supplementary': 'References',
  'preview.research.followUps': 'Unexplored follow-up queries',

  // 工具预览面板头部
  'preview.header.machine': "{app}'s computer",
  'preview.header.openVnc': 'Open remote desktop',
  'preview.header.closePreview': 'Close preview',
  'preview.header.using': '{app} is using',
} as const
