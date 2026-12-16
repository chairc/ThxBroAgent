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
import { messages as enUS } from './messages/en-US'

/** 中文字符与中文标点(源语言字典中不允许出现) */
const CJK_PATTERN = /[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]/

describe('源语言字典', () => {
  it('en-US 中不含中文字符', () => {
    const offenders = Object.entries(enUS).filter(([, value]) => CJK_PATTERN.test(value))

    expect(offenders).toEqual([])
  })
})
