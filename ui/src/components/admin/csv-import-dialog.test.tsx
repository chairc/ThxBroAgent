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

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nProvider } from '@/i18n/provider'
import { CsvImportDialog } from './csv-import-dialog'

const mocks = vi.hoisted(() => ({
  execute: vi.fn(),
  onImported: vi.fn(),
}))

vi.mock('next/navigation', () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn(), refresh: vi.fn() }),
}))

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

function renderDialog(parseRow: (record: Record<string, string>) => { ok: boolean; reason?: string }) {
  return render(
    <I18nProvider initialLocale="zh-CN">
      <CsvImportDialog<string>
        open
        onOpenChange={() => {}}
        title="导入"
        description="上传 CSV"
        headers={['name']}
        templateName="template.csv"
        parseRow={(record) => {
          const parsed = parseRow(record)
          return parsed.ok
            ? { ok: true, value: record.name }
            : { ok: false, reason: parsed.reason ?? 'invalid' }
        }}
        execute={mocks.execute}
        onImported={mocks.onImported}
      />
    </I18nProvider>,
  )
}

async function upload(content: string) {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement
  const file = new File([content], 'rows.csv', { type: 'text/csv' })
  await act(async () => {
    fireEvent.change(input, { target: { files: [file] } })
  })
}

describe('CsvImportDialog', () => {
  beforeEach(() => {
    mocks.execute.mockReset()
    mocks.onImported.mockReset()
    mocks.execute.mockResolvedValue(undefined)
  })

  it('合法行校验后逐行执行并回调刷新', async () => {
    renderDialog(() => ({ ok: true }))

    await upload('name\nAlice\nBob\n')

    expect(await screen.findByText(/共 2 行可导入/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /导入 2 行/ }))

    await waitFor(() => expect(mocks.execute).toHaveBeenCalledTimes(2))
    expect(mocks.execute).toHaveBeenNthCalledWith(1, 'Alice')
    expect(mocks.execute).toHaveBeenNthCalledWith(2, 'Bob')
    expect(mocks.onImported).toHaveBeenCalled()
  })

  it('空数据文件给出提示且导入按钮不可用', async () => {
    renderDialog((record) => (
      record.name ? { ok: true } : { ok: false, reason: '缺少 name' }
    ))

    await upload('name\n\n')

    expect(await screen.findByText(/文件没有数据行/)).toBeTruthy()
    const button = screen.getByRole('button', { name: /导入 0 行/ }) as HTMLButtonElement
    expect(button.disabled).toBe(true)
    expect(mocks.execute).not.toHaveBeenCalled()
  })
})
