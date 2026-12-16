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
 * 文件夹条目递归收集器(附件上传支持选择/拖拽文件夹)
 *
 * 浏览器 FileSystemEntry 最小结构化接口(EntryLike): 便于jsdom单测mock,
 * 生产调用方直接传入 DataTransferItem.webkitGetAsEntry() 的返回值。
 */

/** 目录读取器(对应 FileSystemDirectoryReader 的最小面) */
interface DirReaderLike {
  readEntries: (
    cb: (entries: EntryLike[]) => void,
    err?: (e: unknown) => void,
  ) => void
}

/** 文件系统条目最小接口(文件/目录判别+异步读取) */
export interface EntryLike {
  isFile: boolean
  isDirectory: boolean
  name: string
  file?: (cb: (f: File) => void, err?: (e: unknown) => void) => void
  createReader?: () => DirReaderLike
}

export interface CollectOptions {
  /** 收集文件数上限(超出截断并标记truncated, 默认200) */
  maxFiles?: number
  /** 跳过的目录名(默认常见构建/依赖/缓存目录) */
  skipDirNames?: string[]
}

export interface CollectResult {
  files: File[]
  /** 是否因达到上限被截断 */
  truncated: boolean
  /** 实际跳过的目录名集合(供提示) */
  skippedDirs: string[]
}

const DEFAULT_SKIP_DIRS = [
  'node_modules', '.git', '__pycache__', '.venv', 'venv', 'dist', 'build', '.next',
]

/** 单文件上限(默认200, 与输入框文件夹场景护栏一致) */
export const DEFAULT_MAX_FILES = 200

/**
 * 递归收集条目树中的全部文件
 *
 * 目录按readEntries分批读取(浏览器单批上限100, 循环读到空),
 * 隐藏目录(点开头)与skipDirNames命中目录整棵跳过。
 */
export async function collectFilesFromEntries(
  entries: EntryLike[],
  options: CollectOptions = {},
): Promise<CollectResult> {
  const maxFiles = options.maxFiles ?? DEFAULT_MAX_FILES
  // 自定义跳过目录与默认集合合并(非替换, 默认垃圾目录始终跳过)
  const skipDirs = new Set([...DEFAULT_SKIP_DIRS, ...(options.skipDirNames ?? [])])
  const files: File[] = []
  const skippedDirs = new Set<string>()
  let truncated = false

  const walk = async (list: EntryLike[]): Promise<void> => {
    for (const entry of list) {
      if (truncated) return
      if (entry.isFile && entry.file) {
        if (files.length >= maxFiles) {
          truncated = true
          return
        }
        const file = await promisifyFile(entry)
        if (file) files.push(file)
      } else if (entry.isDirectory && entry.createReader) {
        if (entry.name.startsWith('.') || skipDirs.has(entry.name)) {
          skippedDirs.add(entry.name)
          continue
        }
        const children = await readAllEntries(entry.createReader())
        await walk(children)
      }
    }
  }

  await walk(entries)
  return { files, truncated, skippedDirs: Array.from(skippedDirs) }
}

/** promisify条目的file()回调(异常返回null, 单条目失败不中断整体) */
function promisifyFile(entry: EntryLike): Promise<File | null> {
  return new Promise((resolve) => {
    try {
      entry.file?.(
        (f) => resolve(f),
        () => resolve(null),
      )
    } catch {
      resolve(null)
    }
  })
}

/** 循环readEntries直到空批(浏览器单批最多返回100条) */
function readAllEntries(reader: DirReaderLike): Promise<EntryLike[]> {
  const all: EntryLike[] = []
  const readBatch = (): Promise<void> =>
    new Promise((resolve, reject) => {
      reader.readEntries(
        (batch) => {
          if (!batch.length) return resolve()
          all.push(...batch)
          resolve(readBatch())
        },
        (e) => reject(e),
      )
    })
  return readBatch().then(() => all).catch(() => all)
}
