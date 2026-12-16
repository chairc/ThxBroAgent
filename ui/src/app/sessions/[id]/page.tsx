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

import { useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { SessionDetailView } from '@/components/chat/session-detail-view'
import { AssetNoPermission } from '@/components/asset-permission-gate'
import { useAssetPermission } from '@/hooks/use-asset-permission'
import type { LocalScopePrefs } from '@/lib/local/local-scope'
import { useI18n } from '@/i18n/provider'

type PageProps = Readonly<{
  params: Promise<{ id: string }>
}>

/**
 * 任务详情页：展示会话标题、事件时间线、任务进度与输入框。
 * - 通过 getSessionDetail 获取任务详情与事件列表（若后端返回 events）
 * - 未完成任务通过 chat 空 body 流式拉取事件
 * - 发送消息通过 chat 带 message/attachments 流式追加事件
 * - 支持从 URL 参数读取初始消息（用于首页跳转场景）
 * - ro=1 只读模式（超管从用户管理查看他人会话）: 禁发消息/禁空流,仅回放
 */
export default function SessionDetailPage({ params }: PageProps) {
  const searchParams = useSearchParams()
  const { t } = useI18n()
  const { canRead, canWrite } = useAssetPermission('asset.task.read', 'asset.task.write')
  const [sessionData, setSessionData] = useState<{
    id: string
    readOnly: boolean
    initialMessage?: string
    initialAttachments?: string[]
    initialLocalPrefs?: LocalScopePrefs
    initialSkillIds?: string[]
    hasInitialMessage: boolean
  } | null>(null)

  useEffect(() => {
    params.then(p => {
      // 只读标记(用户管理超管视角跳转)
      const readOnly = searchParams.get('ro') === '1'
      // 尝试从 URL 参数读取初始消息（Base64 编码）
      const initParam = searchParams.get('init')

      if (initParam) {
        try {
          // 解码 Base64
          const decoded = decodeURIComponent(atob(initParam))
          const { message, attachments, localPrefs, skillIds } = JSON.parse(decoded)

          // 一次性设置所有状态
          setSessionData({
            id: p.id,
            readOnly,
            initialMessage: message,
            initialAttachments: attachments,
            initialLocalPrefs: localPrefs,
            initialSkillIds: Array.isArray(skillIds) ? skillIds : undefined,
            hasInitialMessage: true
          })
        } catch (e) {
          console.error('Failed to parse init param:', e)
          setSessionData({
            id: p.id,
            readOnly,
            hasInitialMessage: false
          })
        }
      } else {
        // 没有初始消息
        setSessionData({
          id: p.id,
          readOnly,
          hasInitialMessage: false
        })
      }
    })
  }, [params, searchParams])

  if (!canRead) {
    return <AssetNoPermission />
  }

  if (!sessionData) {
    return <div className="flex items-center justify-center h-full">{t('common.loading')}</div>
  }

  return (
    <SessionDetailView
      key={sessionData.id}
      sessionId={sessionData.id}
      initialMessage={sessionData.initialMessage}
      initialAttachments={sessionData.initialAttachments}
      initialLocalPrefs={sessionData.initialLocalPrefs}
      initialSkillIds={sessionData.initialSkillIds}
      hasInitialMessage={sessionData.hasInitialMessage}
      readOnly={sessionData.readOnly || !canWrite}
    />
  )
}
