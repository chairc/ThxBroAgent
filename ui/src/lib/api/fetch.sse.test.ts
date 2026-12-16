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

import { expect, it } from 'vitest'
import { parseSSEStream } from './fetch'

async function parse(chunks: Uint8Array[]) {
  const messages: [string, string, unknown][] = []
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk)
      controller.close()
    },
  })
  await parseSSEStream(stream, function record(event) {
    messages.push([event.lastEventId, event.type, event.data])
  })
  return messages
}

it.each(['\r\n', '\n', '\r'])('任意拆包都保留事件、编号和 UTF-8 正文 %j', async function checkBoundaries(eol) {
  const bytes = new TextEncoder().encode(
    ['id: e1', 'event: done', 'data: {"text":"完成"}', '', 'event: wait', 'data: {}'].join(eol)
  )
  const expected = [['e1', 'done', { text: '完成' }], ['', 'wait', {}]]
  for (let i = 1; i < bytes.length; i++) {
    expect(await parse([bytes.slice(0, i), bytes.slice(i)])).toEqual(expected)
  }
  const chunks = []
  for (const byte of bytes) chunks.push(Uint8Array.of(byte))
  expect(await parse(chunks)).toEqual(expected)
})
