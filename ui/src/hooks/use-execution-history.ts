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

import {useEffect, useState} from 'react'
import {toast} from 'sonner'
import {TASK_EXECUTION_CHANGED_EVENT} from '@/components/automation/schedule-desc'
import {useI18n} from '@/i18n/provider'
import {taskExecutionApi} from '@/lib/api/task'
import type {ListTaskExecutionData} from '@/lib/api/types'
import {deferTask} from '@/lib/ui/defer'

type HistoryQuery = NonNullable<Parameters<typeof taskExecutionApi.list>[0]>

/** 两个历史视图共用刷新逻辑。筛选变化和卸载使旧查询失效，轮询也只接受最近一次结果。 */
export function useExecutionHistory(
  {task_id, status, trigger_type, task_name, page, page_size}: HistoryQuery,
  setPage?: (page: number) => void,
) {
  const {t} = useI18n()
  const [data, setData] = useState<ListTaskExecutionData>({executions: []})
  const [loading, setLoading] = useState(true)

  useEffect(function watchHistory() {
    let active = true
    let latest = 0
    async function refresh() {
      if (!active) return
      const request = ++latest
      setLoading(true)
      try {
        const result = await taskExecutionApi.list({
          task_id, page, page_size, status: status || undefined,
          trigger_type: trigger_type || undefined, task_name: task_name || undefined,
        })
        if (!active || request !== latest) return
        // 删除当前页最后一项时，以服务端总页数为准。
        if (setPage && page && result.pagination) {
          const lastPage = Math.max(1, result.pagination.total_pages)
          if (page > lastPage) {
            setPage(lastPage)
            return
          }
        }
        setData(result)
      } catch {
        if (!active || request !== latest) return
        toast.error(t('automation.history.loadFailed'))
      } finally {
        if (active && request === latest) setLoading(false)
      }
    }
    deferTask(function initialLoad() {
      if (!active) return
      setData({executions: []})
      return refresh()
    })
    const timer = setInterval(refresh, 30000)
    window.addEventListener(TASK_EXECUTION_CHANGED_EVENT, refresh)
    return function stop() {
      active = false
      clearInterval(timer)
      window.removeEventListener(TASK_EXECUTION_CHANGED_EVENT, refresh)
    }
  }, [task_id, status, trigger_type, task_name, page, page_size, setPage, t])

  return {executions: data.executions ?? [], pagination: data.pagination ?? null, loading}
}
