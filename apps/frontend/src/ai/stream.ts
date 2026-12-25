type StreamEvent =
  | { type: 'delta'; content: string }
  | { type: 'done' }
  | { type: 'error'; message: string }

export async function streamChat(
  path: string,
  message: string,
  includeCase: boolean,
  signal: AbortSignal,
  onChunk: (chunk: string) => void,
) {
  const response = await fetch('/api/v1/' + path + '/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, include_case: includeCase }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(180000)]),
  })
  if (!response.ok || !response.body) {
    throw new Error('Не удалось начать ответ AI-провайдера')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let completed = false
  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (!line) continue
        const event: StreamEvent = JSON.parse(line) as StreamEvent
        if (event.type === 'delta' && typeof event.content === 'string') {
          onChunk(event.content)
        } else if (event.type === 'done') {
          completed = true
        } else if (event.type === 'error') {
          throw new Error(event.message)
        } else {
          throw new Error('Некорректный ответ AI-провайдера')
        }
      }
      if (done) break
    }
    if (!completed || buffer.trim()) {
      throw new Error('Ответ AI-провайдера прерван')
    }
  } finally {
    if (!completed) await reader.cancel()
    reader.releaseLock()
  }
}
