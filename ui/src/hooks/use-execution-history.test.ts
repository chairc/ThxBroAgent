import {act, renderHook, waitFor} from '@testing-library/react'
import {afterEach, expect, it, vi} from 'vitest'
import {toast} from 'sonner'
import {taskExecutionApi} from '@/lib/api/task'
import type {ListTaskExecutionData} from '@/lib/api/types'
import {TASK_EXECUTION_CHANGED_EVENT} from '@/components/automation/schedule-desc'
import {STATUS_CONFIG, STATUS_FILTERS, TRIGGER_FILTERS} from '@/components/automation/history-options'
import {useExecutionHistory} from './use-execution-history'

function pendingList() {
  let resolve!: (data: ListTaskExecutionData) => void
  let reject!: (error: Error) => void
  const promise = new Promise<ListTaskExecutionData>(function create(ok, fail) {
    resolve = ok
    reject = fail
  })
  return {promise, resolve, reject}
}

afterEach(function restore() {
  vi.restoreAllMocks()
})

it('keeps the newest page when earlier filters and refreshes finish later', async function () {
  const first = pendingList()
  const second = pendingList()
  const latest = pendingList()
  const error = vi.spyOn(toast, 'error')
  const list = vi.spyOn(taskExecutionApi, 'list')
    .mockReturnValueOnce(first.promise)
    .mockReturnValueOnce(second.promise)
    .mockReturnValueOnce(latest.promise)
  const view = renderHook(function useFilteredHistory(status: string) {
    return useExecutionHistory({status, trigger_type: TRIGGER_FILTERS[2].value, page_size: 20})
  }, {initialProps: 'success'})
  await waitFor(function loaded() { expect(list).toHaveBeenCalledTimes(1) })
  view.rerender('failed')
  await waitFor(function filtered() {
    expect(list).toHaveBeenLastCalledWith(expect.objectContaining({status: 'failed', trigger_type: 'automatic'}))
  })
  await act(async function refresh() {
    window.dispatchEvent(new Event(TASK_EXECUTION_CHANGED_EVENT))
    second.reject(new Error('stale'))
  })
  expect(view.result.current.loading).toBe(true)
  expect(error).not.toHaveBeenCalled()
  const pagination = {page: 1, page_size: 20, total: 4, total_pages: 1}
  await act(async function resolve() { latest.resolve({executions: [], pagination}) })
  await act(async function late() { first.resolve({executions: []}) })
  expect(view.result.current.pagination).toEqual(pagination)
  expect(view.result.current.loading).toBe(false)
})

it('returns to the last nonempty page after deletion', async function () {
  const setPage = vi.fn()
  const pagination = {page: 3, page_size: 20, total: 40, total_pages: 2}
  vi.spyOn(taskExecutionApi, 'list').mockResolvedValue({executions: [], pagination})
  renderHook(function usePagedHistory() {
    return useExecutionHistory({page: 3, page_size: 20}, setPage)
  })
  await waitFor(function back() { expect(setPage).toHaveBeenCalledWith(2) })
})

it('labels waiting runs separately from success and keeps historical filters', function () {
  expect(STATUS_CONFIG.waiting.key).toBe('automation.status.waiting')
  expect(STATUS_FILTERS.map(function value(option) { return option.value }))
    .toEqual(['', 'success', 'failed', 'running', 'waiting'])
})
