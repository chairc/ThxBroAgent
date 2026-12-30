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
 * CSV 序列化与解析（RFC 4180 子集）
 *
 * 仅处理逗号分隔、双引号转义与 CRLF；不引入第三方依赖，
 * 供管理端用户/组织/角色/权限的导入导出共用。
 */

/** 可写入 CSV 的单元格类型 */
export type CsvCell = string | number | boolean | null | undefined

/** 单元格需要加引号的条件（避免正则字面量含引号，便于 i18n 扫描器解析） */
function needsQuote(text: string): boolean {
  return text.includes('"') || text.includes(',')
    || text.includes('\n') || text.includes('\r')
}

/**
 * 转义单个单元格
 *
 * Args:
 *   cell: 原始值
 *
 * Returns:
 *   CSV 安全文本（含逗号/引号/换行时用双引号包裹）
 */
function escapeCell(cell: CsvCell): string {
  const text = cell === null || cell === undefined ? '' : String(cell)
  return needsQuote(text) ? `"${text.split('"').join('""')}"` : text
}

/**
 * 序列化为 CSV 文本
 *
 * Args:
 *   rows: 二维表（首行通常是表头）
 *
 * Returns:
 *   CSV 文本，行尾使用 CRLF（Excel 兼容）
 */
export function serializeCsv(rows: readonly (readonly CsvCell[])[]): string {
  return rows.map((row) => row.map(escapeCell).join(',')).join('\r\n')
}

/**
 * 解析 CSV 文本
 *
 * Args:
 *   text: CSV 原始文本（可带 BOM）
 *
 * Returns:
 *   二维数组；全空行会被剔除
 */
export function parseCsv(text: string): string[][] {
  const source = text.replace(/^\uFEFF/, '')
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let inQuotes = false

  for (let index = 0; index < source.length; index += 1) {
    const char = source[index]
    if (inQuotes) {
      if (char !== '"') {
        field += char
        continue
      }
      if (source[index + 1] === '"') {
        field += '"'
        index += 1
        continue
      }
      inQuotes = false
      continue
    }
    if (char === '"') {
      inQuotes = true
      continue
    }
    if (char === ',') {
      row.push(field)
      field = ''
      continue
    }
    if (char === '\n') {
      row.push(field)
      rows.push(row)
      row = []
      field = ''
      continue
    }
    if (char !== '\r') {
      field += char
    }
  }
  if (field !== '' || row.length > 0) {
    row.push(field)
    rows.push(row)
  }
  return rows.filter((item) => item.some((cell) => cell.trim() !== ''))
}

/**
 * 把表头与数据行组装为对象数组
 *
 * Args:
 *   rows: `parseCsv` 的结果
 *
 * Returns:
 *   `{ 表头: 值 }` 数组；缺少表头时返回空数组
 */
export function csvToRecords(rows: string[][]): Record<string, string>[] {
  if (rows.length === 0) return []
  const [header, ...body] = rows
  const keys = header.map((cell) => cell.trim())
  return body.map((cells) => Object.fromEntries(
    keys.map((key, index) => [key, (cells[index] ?? '').trim()]),
  ))
}

/**
 * 触发浏览器下载
 *
 * Args:
 *   filename: 下载文件名
 *   content: 文件文本
 *   mime: MIME 类型（默认 CSV）
 */
export function downloadCsv(
  filename: string,
  content: string,
  mime = 'text/csv;charset=utf-8',
): void {
  if (typeof window === 'undefined') return
  // BOM 让 Excel 正确识别 UTF-8 中文
  const blob = new Blob([`\uFEFF${content}`], { type: mime })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

/**
 * 读取用户选择的文件文本
 *
 * Args:
 *   file: 文件对象
 *
 * Returns:
 *   UTF-8 文本
 */
export function readFileAsText(file: File): Promise<string> {
  return file.text()
}
