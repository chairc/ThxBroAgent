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

import { describe, expect, it } from 'vitest'

import { csvToRecords, parseCsv, serializeCsv } from './csv'

describe('identity/csv', () => {
  it('序列化时转义逗号、引号与换行', () => {
    const csv = serializeCsv([
      ['name', 'description'],
      ['设计中心', '包含 "引号", 逗号'],
      ['多行', '第一行\n第二行'],
    ])

    expect(csv).toBe(
      'name,description\r\n' +
      '设计中心,"包含 ""引号"", 逗号"\r\n' +
      '多行,"第一行\n第二行"',
    )
  })

  it('解析带引号与转义的 CSV', () => {
    const rows = parseCsv(
      'name,description\r\n' +
      '设计中心,"包含 ""引号"", 逗号"\r\n' +
      '多行,"第一行\n第二行"\r\n',
    )

    expect(rows).toEqual([
      ['name', 'description'],
      ['设计中心', '包含 "引号", 逗号'],
      ['多行', '第一行\n第二行'],
    ])
  })

  it('剔除全空行并剥离 BOM', () => {
    const rows = parseCsv('\uFEFFa,b\n\n,\n1,2\n')
    expect(rows).toEqual([['a', 'b'], ['1', '2']])
  })

  it('按表头组装记录，缺列补空串', () => {
    const records = csvToRecords(parseCsv('slug,name,owner\nit-org,IT Org\n'))
    expect(records).toEqual([{ slug: 'it-org', name: 'IT Org', owner: '' }])
  })

  it('空文本返回空数组', () => {
    expect(parseCsv('')).toEqual([])
    expect(csvToRecords([])).toEqual([])
  })
})
