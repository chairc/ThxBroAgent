#!/usr/bin/env node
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
 * i18n 中文残留扫描(零依赖 Node 脚本)
 *
 * 目的: 防止业务代码再次直接写中文用户可见文案。
 * - 扫描 ui/src 下全部 .ts/.tsx, 排除 i18n/messages(字典本身就是中英对照)与测试文件;
 * - 先剥离注释(// 与 /* *\/, 含 JSX {/* *\/}), 再检查剩余内容里的中文字符;
 * - 诊断输出(console.*)与白名单条目(数据语义匹配/接口数据等)不计入违规。
 *
 * 用法:
 *   node scripts/check-i18n.mjs           # 人类可读输出, 有违规时退出码 1
 *   node scripts/check-i18n.mjs --json    # 机器可读输出
 *   node scripts/check-i18n.mjs --list    # 仅列出命中位置(含白名单)
 */
import { readdir, readFile } from 'node:fs/promises'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..')
const SRC = join(ROOT, 'src')
const CJK = /[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]/

/**
 * 白名单: 明确不能翻译或不属于用户可见文案的中文
 *
 * 每条必须写理由; `match` 为该行必须包含的片段(子串或正则)。
 */
const WHITELIST = [
  {
    file: 'lib/session/session-events.ts',
    match: /正在准备运行环境|任务执行中|正在思考|异步任务\[|命令仍在沙箱中执行/,
    reason: '心跳文案前缀: 与后端 SSE 文本匹配, 属数据语义判定, 翻译会导致心跳失效',
  },
  {
    file: 'lib/session/session-events.ts',
    match: '（历史轮次思考占位）',
    reason: '与后端 REASONING_BACKFILL_PLACEHOLDER 对齐的占位符, 用于过滤历史脏数据',
  },
  {
    file: 'components/chat/session-detail-view.tsx',
    match: /新对话|未命名任务|未命名会话/,
    reason: '后端生成的占位标题集合, 用于标题补位判定(数据语义, 不做展示翻译)',
  },
  {
    file: 'hooks/use-session-detail.ts',
    match: '新对话',
    reason: '后端占位标题比较, 属数据语义判定',
  },
  {
    file: 'lib/config/app-config.ts',
    match: '助手',
    reason: 'APP_ASSISTANT_NAME 构建期品牌后缀, 当前零引用, 待独立清理(见 spec 偏差)',
  },
  {
    file: /skill-(manager|management)\.tsx$/,
    match: /用户编辑技能|管理端编辑技能/,
    reason: '技能变更说明(change_note)作为接口数据提交, 不用于界面展示',
  },
  {
    file: 'components/admin/skill-management.tsx',
    match: '，',
    reason: '标签输入按中英文逗号拆分, 属输入解析而非展示文案',
  },
  {
    file: 'components/admin/mcp-management.tsx',
    match: /POLLING_DESC_RE|CACHEABLE_DESC_RE|IDEMPOTENT_DESC_RE/,
    reason: '匹配后端中文工具描述以推断轮询/缓存/幂等能力, 属数据语义',
  },
  {
    file: 'components/automation/attachment-uploader.tsx',
    match: /locale === 'zh-CN'/,
    reason: '文件名引用符与分隔符按语言分支(中文「」/顿号, 英文引号/逗号)',
  },
  {
    file: 'components/automation/schedule-desc.ts',
    match: '、',
    reason: '中文顿号作为多值分隔符, 由 locale 分支选择',
  },
  {
    file: 'components/chat/error-card.tsx',
    match: /（\.\*）/,
    reason: '剥离文案尾部全角括号内容(括号由后端/模型生成), 属数据清洗',
  },
  {
    file: 'i18n/config.ts',
    match: '简体中文',
    reason: '语言自称(各语言用自身文字显示), 不参与翻译',
  },
  {
    file: 'lib/chat/group-collaboration.ts',
    match: '，',
    reason: '@ 提及解析正则需识别中英文标点, 属数据解析',
  },
  {
    file: 'providers/projects-provider.tsx',
    match: '必须在 ProjectsProvider 内使用',
    reason: '开发者错误(Provider 嵌套误用), 不面向终端用户',
  },
  {
    file: 'providers/sessions-provider.tsx',
    match: '必须在 SessionsProvider 内使用',
    reason: '开发者错误(Provider 嵌套误用), 不面向终端用户',
  },
  {
    file: 'components/knowledge/document-import-dialog.tsx',
    match: /文档:|数据:|代码:/,
    reason: '扩展名分组的内部键, 仅取 Object.values 判断可导入类型, 不渲染',
  },
]

/** 诊断输出行(console.* / logger.*)中的中文不视为用户可见文案 */
const DIAGNOSTIC_LINE = /console\.(log|warn|error|info|debug)\s*\(|logger\.(debug|info|warning|error|exception)\s*\(/

/** 递归收集待扫描文件 */
async function collectFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  const files = []
  for (const entry of entries.sort((a, b) => a.name.localeCompare(b.name))) {
    const full = join(dir, entry.name)
    if (entry.isDirectory()) {
      if (entry.name === 'node_modules' || entry.name === 'messages') {
        // messages 目录只存在于 i18n 下, 由下方路径判断兜底排除
        if (entry.name === 'node_modules') continue
        if (relative(SRC, full).split(sep).join('/') === 'i18n/messages') continue
      }
      files.push(...await collectFiles(full))
      continue
    }
    if (!/\.(ts|tsx)$/.test(entry.name)) continue
    if (/\.test\.(ts|tsx)$/.test(entry.name)) continue
    files.push(full)
  }
  return files
}

/**
 * 剥离注释, 保留字符串与 JSX 文本
 *
 * 简易状态机: 只处理行注释/块注释与三种字符串, 足以覆盖本项目代码风格,
 * 避免 "http://" 被误当注释。
 */
function stripComments(source) {
  let out = ''
  let i = 0
  let state = 'normal'
  while (i < source.length) {
    const ch = source[i]
    const next = source[i + 1]
    if (state === 'normal') {
      if (ch === '/' && next === '/') { state = 'line'; i += 2; continue }
      if (ch === '/' && next === '*') { state = 'block'; i += 2; continue }
      if (ch === "'") { state = 'single'; out += ch; i += 1; continue }
      if (ch === '"') { state = 'double'; out += ch; i += 1; continue }
      if (ch === '`') { state = 'template'; out += ch; i += 1; continue }
      out += ch; i += 1; continue
    }
    if (state === 'line') {
      if (ch === '\n') { state = 'normal'; out += ch }
      i += 1; continue
    }
    if (state === 'block') {
      if (ch === '*' && next === '/') { state = 'normal'; i += 2; continue }
      if (ch === '\n') out += ch
      i += 1; continue
    }
    // 字符串: 保留内容, 处理转义
    if (ch === '\\') { out += ch + (next ?? ''); i += 2; continue }
    if (state === 'single' && ch === "'") { state = 'normal'; out += ch; i += 1; continue }
    if (state === 'double' && ch === '"') { state = 'normal'; out += ch; i += 1; continue }
    if (state === 'template' && ch === '`') { state = 'normal'; out += ch; i += 1; continue }
    out += ch; i += 1
  }
  return out
}

/** 判断某行是否被白名单覆盖 */
function whitelisted(relPath, line) {
  return WHITELIST.find((rule) => {
    const fileHit = typeof rule.file === 'string' ? relPath === rule.file : rule.file.test(relPath)
    if (!fileHit) return false
    return typeof rule.match === 'string' ? line.includes(rule.match) : rule.match.test(line)
  })
}

async function main() {
  const args = new Set(process.argv.slice(2))
  const files = await collectFiles(SRC)
  const violations = []
  const suppressed = []

  for (const file of files) {
    const relPath = relative(SRC, file).split(sep).join('/')
    const raw = await readFile(file, 'utf8')
    const lines = stripComments(raw).split('\n')
    lines.forEach((line, index) => {
      if (!CJK.test(line)) return
      const hit = { file: relPath, line: index + 1, text: line.trim().slice(0, 160) }
      if (DIAGNOSTIC_LINE.test(line)) { suppressed.push({ ...hit, reason: '诊断输出(console/logger)' }); return }
      if (whitelisted(relPath, line)) { suppressed.push({ ...hit, reason: '白名单' }); return }
      violations.push(hit)
    })
  }

  if (args.has('--json')) {
    console.log(JSON.stringify({ violations, suppressed }, null, 2))
  } else {
    if (args.has('--list')) {
      for (const item of suppressed) {
        console.log(`[skip:${item.reason}] ${item.file}:${item.line}  ${item.text}`)
      }
    }
    if (violations.length === 0) {
      console.log(`✓ i18n 扫描通过: ${files.length} 个文件, 无中文残留(忽略 ${suppressed.length} 处诊断/白名单)`)
    } else {
      console.error(`✗ i18n 扫描发现 ${violations.length} 处未登记的中文字面量:`)
      for (const item of violations) {
        console.error(`  ${item.file}:${item.line}  ${item.text}`)
      }
      console.error('处理方式: 迁到 ui/src/i18n/messages, 或在 scripts/check-i18n.mjs 的 WHITELIST 登记理由。')
    }
  }
  process.exit(violations.length === 0 ? 0 : 1)
}

main().catch((error) => {
  console.error('i18n 扫描失败:', error)
  process.exit(1)
})
