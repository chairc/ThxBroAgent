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

'use client'

import { useCallback, useEffect, useState, type CSSProperties } from 'react'
import { ChevronDown, ChevronRight, Folder, FolderOpen } from 'lucide-react'
import { useI18n } from '@/i18n/provider'
import { useMotion } from '@/providers/motion-provider'
import { driveApi } from '@/lib/api/drive'
import type { DriveEntry } from '@/lib/api/types'
import { cn } from '@/lib/utils'

type TreeFolderProps = Readonly<{
  folder: DriveEntry
  depth: number
  /** 从根到当前节点的祖先链(不含自身), 供上层还原完整路径 */
  ancestors: DriveEntry[]
  currentFolderId: string | null
  expanded: boolean
  /** 全部已展开节点, 供子节点判断自身展开态 */
  expandedIds: ReadonlySet<string>
  onToggle: (folderId: string) => void
  onSelect: (folder: DriveEntry, ancestors: DriveEntry[]) => void
  refreshKey: number
}>

function TreeFolder({
  folder,
  depth,
  ancestors,
  currentFolderId,
  expanded,
  expandedIds,
  onToggle,
  onSelect,
  refreshKey,
}: TreeFolderProps) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [children, setChildren] = useState<DriveEntry[]>([])
  const [loading, setLoading] = useState(false)

  const loadChildren = useCallback(async () => {
    setLoading(true)
    try {
      const data = await driveApi.listEntries({ parent_id: folder.entry_id })
      setChildren(data.entries.filter((entry) => entry.entry_type === 'folder'))
    } catch {
      setChildren([])
    } finally {
      setLoading(false)
    }
  }, [folder.entry_id])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 展开文件夹时懒加载子目录
    if (expanded) void loadChildren()
  }, [expanded, loadChildren, refreshKey])

  const active = currentFolderId === folder.entry_id
  const childAncestors = [...ancestors, folder]

  return (
    <div>
      <div
        className={cn(
          'flex items-center gap-1 rounded-md px-2 py-1.5 text-sm transition-colors',
          active ? 'bg-primary/10 text-primary' : 'hover:bg-muted'
        )}
        style={{ paddingLeft: `${6 + depth * 12}px` }}
      >
        <button
          type="button"
          aria-label={expanded ? 'collapse' : 'expand'}
          className="flex size-5 cursor-pointer items-center justify-center text-muted-foreground"
          onClick={() => onToggle(folder.entry_id)}
        >
          {expanded ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
        </button>
        <button
          type="button"
          className="flex min-w-0 flex-1 cursor-pointer items-center gap-1.5 text-left"
          onClick={() => onSelect(folder, ancestors)}
        >
          {expanded ? (
            <FolderOpen className="size-4 shrink-0" />
          ) : (
            <Folder className="size-4 shrink-0" />
          )}
          <span className="truncate">{folder.name}</span>
        </button>
      </div>
      {expanded && (
        <div className={cn(motionEnabled && 'motion-fade-up')}>
          {loading && (
            <p className="px-4 py-1 text-xs text-muted-foreground">{t('library.common.loading')}</p>
          )}
          {!loading && children.length === 0 && (
            <p
              className="py-1 text-xs text-muted-foreground"
              style={{ paddingLeft: `${20 + depth * 12}px` }}
            >
              {t('library.tree.empty')}
            </p>
          )}
          {children.map((child) => (
            <TreeFolder
              key={child.entry_id}
              folder={child}
              depth={depth + 1}
              ancestors={childAncestors}
              currentFolderId={currentFolderId}
              expanded={expandedIds.has(child.entry_id)}
              expandedIds={expandedIds}
              onToggle={onToggle}
              onSelect={onSelect}
              refreshKey={refreshKey}
            />
          ))}
        </div>
      )}
    </div>
  )
}

/**
 * 文件夹树
 *
 * 根目录固定展示；子文件夹按需懒加载，避免一次性拉取全部节点。
 * 展开状态由 `currentPathIds` 驱动：在文件列表里进入任意文件夹后，
 * 树自动展开该文件夹的全部祖先并高亮当前节点。
 */
export function DriveTree({
  currentFolderId,
  currentPathIds,
  onSelectRoot,
  onSelectFolder,
  refreshKey,
}: Readonly<{
  currentFolderId: string | null
  /** 根到当前文件夹的 id 链(含当前), 用于自动展开 */
  currentPathIds: string[]
  onSelectRoot: () => void
  onSelectFolder: (folder: DriveEntry, ancestors: DriveEntry[]) => void
  refreshKey: number
}>) {
  const { t } = useI18n()
  const { enabled: motionEnabled } = useMotion()
  const [rootFolders, setRootFolders] = useState<DriveEntry[]>([])
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set())
  const [loading, setLoading] = useState(true)

  // 路径变化时仅展开当前路径: 其他分支(含上一级进入过的兄弟目录)合上,
  // 避免多次导航后树里残留大量展开节点
  const pathKey = currentPathIds.join(',')
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入文件夹后只展开其祖先链, 其余分支合上
    setExpandedIds(new Set(currentPathIds.filter(Boolean)))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- 以 id 链文本作为稳定依赖
  }, [pathKey])

  const toggle = useCallback((folderId: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev)
      if (next.has(folderId)) next.delete(folderId)
      else next.add(folderId)
      return next
    })
  }, [])

  useEffect(() => {
    let alive = true
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 刷新时重新拉取根目录文件夹
    setLoading(true)
    driveApi
      .listEntries()
      .then((data) => {
        if (alive) setRootFolders(data.entries.filter((entry) => entry.entry_type === 'folder'))
      })
      .catch(() => {
        if (alive) setRootFolders([])
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [refreshKey])

  return (
    <div className="flex flex-col gap-1" aria-label={t('library.tree.title')}>
      <button
        type="button"
        className={cn(
          'flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1.5 text-sm transition-colors',
          currentFolderId === null ? 'bg-primary/10 text-primary' : 'hover:bg-muted'
        )}
        onClick={onSelectRoot}
      >
        <Folder className="size-4" />
        <span className="truncate">{t('library.common.root')}</span>
      </button>
      {loading && (
        <p className="px-2 py-1 text-xs text-muted-foreground">{t('library.common.loading')}</p>
      )}
      {rootFolders.map((folder, index) => (
        <div
          key={folder.entry_id}
          className={cn(motionEnabled && 'motion-list-item')}
          style={
            motionEnabled
              ? ({ '--motion-index': String(Math.min(index, 7)) } as CSSProperties)
              : undefined
          }
        >
          <TreeFolder
            folder={folder}
            depth={0}
            ancestors={[]}
            currentFolderId={currentFolderId}
            expanded={expandedIds.has(folder.entry_id)}
            expandedIds={expandedIds}
            onToggle={toggle}
            onSelect={onSelectFolder}
            refreshKey={refreshKey}
          />
        </div>
      ))}
    </div>
  )
}
