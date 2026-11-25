'use client'

import { useCallback, useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Archive, RefreshCw } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { adminApi } from '@/lib/api'
import type { AdminOrphanAssetGroup, AdminOrphanAssets } from '@/lib/api/types'

type GroupKey = keyof AdminOrphanAssets

const GROUPS: { key: GroupKey; label: string; hint: string }[] = [
  { key: 'skills', label: '个人技能', hint: '属主用户已不存在；可批量归档（不删数据，可恢复）' },
  { key: 'bots', label: 'Bot', hint: '属主已不存在；需人工决定转移或归档' },
  { key: 'mcp_servers', label: '自建 MCP', hint: '属主已不存在；配置与密钥仍在，建议转移或删除' },
  { key: 'a2a_servers', label: '自建 A2A', hint: '属主已不存在；凭证仍在，建议转移或删除' },
  { key: 'session_bot_bindings', label: '会话-Bot 绑定', hint: '绑定的 Bot 已删除；会话仍可打开，仅绑定失效' },
]

function GroupCard({
  label,
  hint,
  group,
}: {
  label: string
  hint: string
  group: AdminOrphanAssetGroup
}) {
  return (
    <div className="rounded-lg border bg-card p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">{label}</span>
        <Badge variant={group.total > 0 ? 'destructive' : 'secondary'}>{group.total} 个</Badge>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">{hint}</p>
      {group.sample.length > 0 && (
        <ul className="mt-2 max-h-32 space-y-0.5 overflow-y-auto text-xs text-muted-foreground">
          {group.sample.map((item) => (
            <li key={item} className="truncate font-mono">{item}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * 管理端「孤儿资产报告」（仅超级管理员）
 *
 * 只读盘点属主已不存在的技能/Bot/MCP/A2A 与会话绑定；
 * 唯一批量处置入口是归档孤儿技能（软删，可恢复）。
 */
export function OrphanAssets() {
  const [data, setData] = useState<AdminOrphanAssets | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [archiving, setArchiving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setData(await adminApi.listOrphanAssets())
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载孤儿资产报告失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- 进入页面时拉取孤儿资产报告
    void load()
  }, [load])

  const handleArchive = async () => {
    setArchiving(true)
    try {
      const result = await adminApi.archiveOrphanSkills()
      toast.success(`已归档 ${result.archived} 个孤儿技能`)
      setConfirmOpen(false)
      await load()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '归档孤儿技能失败')
    } finally {
      setArchiving(false)
    }
  }

  const totalOrphans = data
    ? Object.values(data).reduce((sum, group) => sum + group.total, 0)
    : 0

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-medium">孤儿资产报告</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            盘点属主已不存在的资产，共 {totalOrphans} 项；本页只读，不会自动删除任何数据。
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={loading || !data || data.skills.total === 0}
            onClick={() => setConfirmOpen(true)}
          >
            <Archive className="mr-1 h-4 w-4" />
            归档孤儿技能
          </Button>
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`mr-1 h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            刷新
          </Button>
        </div>
      </div>

      {loading ? (
        <p className="py-12 text-center text-sm text-muted-foreground">加载中...</p>
      ) : error ? (
        <div className="flex flex-col items-center gap-2 py-12 text-sm text-destructive">
          <p>{error}</p>
          <Button variant="outline" size="sm" onClick={() => void load()}>重试</Button>
        </div>
      ) : data ? (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {GROUPS.map((group) => (
            <GroupCard
              key={group.key}
              label={group.label}
              hint={group.hint}
              group={data[group.key]}
            />
          ))}
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title="归档孤儿技能"
        description={`将归档 ${data?.skills.total ?? 0} 个属主已不存在的个人技能。归档为软删除，数据保留且可恢复。`}
        confirmText="确认归档"
        loading={archiving}
        onConfirm={() => void handleArchive()}
      />
    </div>
  )
}
