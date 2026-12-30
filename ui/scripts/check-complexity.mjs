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
 * 新改代码复杂度门禁（TypeScript AST 近似统计，口径与审计 spec §1 一致）
 *
 * - 每个函数基础复杂度 1，if / 循环 / catch / 三元 / 逻辑与或空值合并 / switch case 各计 1 分支
 * - 控制流最大嵌套统计 if / 循环 / switch / try / 三元表达式层级
 * - 只统计函数自身（跳过嵌套函数体），嵌套函数单独评估
 * - 默认扫描 git 新增（未跟踪或暂存新增）的 ui/src 非测试源码；
 *   也可显式传入文件/目录路径。存量热点不在默认范围，按 spec 逐项评估。
 *
 * 用法:
 *   node scripts/check-complexity.mjs                  # 新增源码门禁
 *   node scripts/check-complexity.mjs src/lib/foo.ts   # 指定文件/目录
 */

import { execFileSync } from 'node:child_process'
import { readdir, readFile, stat } from 'node:fs/promises'
import { extname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..')
const REPO = resolve(ROOT, '..')
const MAX_COMPLEXITY = 20
const MAX_DEPTH = 4

function isFunctionLike(node) {
  return (
    ts.isFunctionDeclaration(node) ||
    ts.isFunctionExpression(node) ||
    ts.isArrowFunction(node) ||
    ts.isMethodDeclaration(node) ||
    ts.isGetAccessorDeclaration(node) ||
    ts.isSetAccessorDeclaration(node) ||
    ts.isConstructorDeclaration(node)
  )
}

function countComplexity(fn) {
  let complexity = 1
  let maxDepth = 0

  function walk(node, depth) {
    if (node !== fn && isFunctionLike(node)) return
    let nextDepth = depth

    if (
      ts.isIfStatement(node) ||
      ts.isForStatement(node) ||
      ts.isForInStatement(node) ||
      ts.isForOfStatement(node) ||
      ts.isWhileStatement(node) ||
      ts.isDoStatement(node) ||
      ts.isSwitchStatement(node) ||
      ts.isTryStatement(node)
    ) {
      nextDepth = depth + 1
      maxDepth = Math.max(maxDepth, nextDepth)
    } else if (ts.isConditionalExpression(node)) {
      nextDepth = depth + 1
      maxDepth = Math.max(maxDepth, nextDepth)
    }

    if (
      ts.isIfStatement(node) ||
      ts.isForStatement(node) ||
      ts.isForInStatement(node) ||
      ts.isForOfStatement(node) ||
      ts.isWhileStatement(node) ||
      ts.isDoStatement(node) ||
      ts.isCatchClause(node) ||
      ts.isConditionalExpression(node) ||
      ts.isCaseClause(node) ||
      ts.isDefaultClause(node) ||
      (ts.isBinaryExpression(node) &&
        [
          ts.SyntaxKind.AmpersandAmpersandToken,
          ts.SyntaxKind.BarBarToken,
          ts.SyntaxKind.QuestionQuestionToken,
        ].includes(node.operatorToken.kind))
    ) {
      complexity += 1
    }

    ts.forEachChild(node, (child) => walk(child, nextDepth))
  }

  if (fn.body) walk(fn.body, 0)
  return { complexity, depth: maxDepth }
}

function functionName(node) {
  if (node.name && ts.isIdentifier(node.name)) return node.name.text
  if (node.name) return node.name.getText()
  if ((ts.isArrowFunction(node) || ts.isFunctionExpression(node)) && node.parent) {
    if (ts.isVariableDeclaration(node.parent) && ts.isIdentifier(node.parent.name)) {
      return node.parent.name.text
    }
    if (ts.isPropertyAssignment(node.parent)) return node.parent.name.getText()
  }
  return '<anonymous>'
}

async function analyzeFile(filePath) {
  const text = await readFile(filePath, 'utf8')
  const source = ts.createSourceFile(
    filePath,
    text,
    ts.ScriptTarget.Latest,
    true,
    filePath.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS
  )
  const results = []
  function collect(node) {
    if (isFunctionLike(node)) {
      const { complexity, depth } = countComplexity(node)
      const line = source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1
      results.push({
        file: relative(REPO, filePath),
        line,
        name: functionName(node),
        complexity,
        depth,
      })
    }
    ts.forEachChild(node, collect)
  }
  collect(source)
  return results
}

async function collectPathEntries(target, out) {
  let info
  try {
    info = await stat(target)
  } catch {
    return
  }
  if (info.isDirectory()) {
    const entries = await readdir(target, { withFileTypes: true })
    for (const entry of entries) {
      const full = join(target, entry.name)
      if (entry.isDirectory()) await collectPathEntries(full, out)
      else if (entry.isFile()) await collectPathEntries(full, out)
    }
    return
  }
  if (!['.ts', '.tsx'].includes(extname(target))) return
  if (/\.test\.(ts|tsx)$/.test(target) || target.endsWith('.d.ts')) return
  out.push(target)
}

async function defaultTargets() {
  const out = execFileSync('git', ['-C', REPO, 'status', '--porcelain'], { encoding: 'utf8' })
  const files = []
  for (const line of out.split('\n')) {
    if (!line) continue
    const status = line.slice(0, 2)
    const rel = line.slice(3).trim().replace(/^"|"$/g, '')
    if (!rel.startsWith('ui/src/')) continue
    if (!(status === '??' || status[0] === 'A')) continue
    if (!/\.(ts|tsx)$/.test(rel) || /\.test\.(ts|tsx)$/.test(rel) || rel.endsWith('.d.ts')) continue
    files.push(resolve(REPO, rel))
  }
  return files
}

const args = process.argv.slice(2)
const targets = []
if (args.length === 0) {
  targets.push(...(await defaultTargets()))
} else {
  for (const arg of args) {
    const target = resolve(process.cwd(), arg)
    await collectPathEntries(target, targets)
  }
}

const findings = []
for (const file of targets) {
  findings.push(...(await analyzeFile(file)))
}

const violations = findings.filter(
  (item) => item.complexity > MAX_COMPLEXITY || item.depth > MAX_DEPTH
)

if (violations.length > 0) {
  for (const item of violations) {
    console.error(
      `✗ ${item.file}:${item.line} ${item.name} 复杂度=${item.complexity} 嵌套=${item.depth}`
    )
  }
  console.error(
    `复杂度门禁失败: ${violations.length} 项超过阈值（复杂度 ≤${MAX_COMPLEXITY}，嵌套 ≤${MAX_DEPTH}）`
  )
  process.exit(1)
}

console.log(
  `✓ 复杂度门禁通过: ${targets.length} 个文件 / ${findings.length} 个函数（阈值：复杂度 ≤${MAX_COMPLEXITY}，嵌套 ≤${MAX_DEPTH}）`
)
