import { afterEach, expect, test, vi } from 'vitest'
import { streamChat } from './stream'

afterEach(() => vi.unstubAllGlobals())

function response(chunks: string[]) {
  const encoder = new TextEncoder()
  return new Response(
    new ReadableStream({
      start(controller) {
        for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
        controller.close()
      },
    }),
  )
}

test('передаёт части ответа и ожидает завершения', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(
        response([
          '{"type":"delta","content":"Пер',
          'вая часть"}\n{"type":"delta","content":" ответа"}\n',
          '{"type":"done"}\n',
        ]),
      ),
  )
  const chunks: string[] = []
  await streamChat(
    'cases/id/ai/messages',
    'Вопрос',
    false,
    new AbortController().signal,
    (chunk) => chunks.push(chunk),
  )
  expect(chunks.join('')).toBe('Первая часть ответа')
})

test('сообщает о незавершённом ответе', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(response(['{"type":"delta","content":"Текст"}\n'])),
  )
  await expect(
    streamChat(
      'cases/id/ai/messages',
      'Вопрос',
      false,
      new AbortController().signal,
      () => {},
    ),
  ).rejects.toThrow('Ответ AI-провайдера прерван')
})
