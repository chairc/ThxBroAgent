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

it.each(['\r\n', '\n', '\r'])('任意拆包都保留事件、编号和 UTF-8 正文 %j', async eol => {
  const bytes = new TextEncoder().encode(
    ['id: e1', 'event: done', 'data: {"text":"完成"}', '', 'event: wait', 'data: {}'].join(eol)
  )
  const expected = [['e1', 'done', { text: '完成' }], ['', 'wait', {}]]
  for (let i = 1; i < bytes.length; i++) {
    expect(await parse([bytes.slice(0, i), bytes.slice(i)])).toEqual(expected)
  }
  expect(await parse(Array.from(bytes, byte => Uint8Array.of(byte)))).toEqual(expected)
})
