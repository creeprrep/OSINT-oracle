import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../intelligence/api'
import { Button } from '../ui/button'
import { Agents, SourceRecords } from './Agents'
import { streamChat } from './stream'

type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  source_ids: string[]
  created_at: string
}

export function Assistant({ caseId }: { caseId: string }) {
  const [message, setMessage] = useState('')
  const [includeCase, setIncludeCase] = useState(false)
  const [partial, setPartial] = useState('')
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [caseId])
  const cache = useQueryClient()
  const path = 'cases/' + caseId + '/ai/messages'
  const history = useQuery({
    queryKey: ['ai-chat', caseId],
    queryFn: () => api<ChatMessage[]>(path),
  })
  const send = useMutation({
    mutationFn: async (content: string) => {
      setPartial('')
      const active = new AbortController()
      controller.current = active
      try {
        await streamChat(path, content, includeCase, active.signal, (chunk) =>
          setPartial((previous) => previous + chunk),
        )
      } finally {
        if (controller.current === active) controller.current = null
      }
    },
    onSuccess: async (_result, submitted) => {
      setMessage((current) => (current === submitted ? '' : current))
      await cache.invalidateQueries({ queryKey: ['ai-chat', caseId] })
      setPartial('')
    },
  })
  return (
    <>
      <section className="record-panel">
        <h2>AI-помощник</h2>
        <p className="muted">
          Проверяйте выводы и источники. Сообщение и история чата отправляются
          настроенному провайдеру.
        </p>
        {history.isPending ? (
          <p role="status">Загрузка сообщений…</p>
        ) : history.isError ? (
          <p role="alert" className="error-text">
            {history.error.message}
          </p>
        ) : history.data.length === 0 ? (
          <p className="muted">Сообщений пока нет.</p>
        ) : (
          <div className="record-list">
            {history.data.map((entry) => (
              <article className="observation" key={entry.id}>
                <strong>{entry.role === 'user' ? 'Вы' : 'Помощник'}</strong>
                <p className="assistant-message">{entry.content}</p>
                {entry.role === 'assistant' &&
                  (entry.source_ids?.length ?? 0) > 0 && (
                    <SourceRecords
                      caseId={caseId}
                      path={`messages/${entry.id}`}
                    />
                  )}
              </article>
            ))}
          </div>
        )}
        {partial && (
          <article className="observation" aria-live="polite">
            <strong>
              {send.isError ? 'Ответ прерван' : 'Помощник отвечает…'}
            </strong>
            <p className="assistant-message">{partial}</p>
          </article>
        )}
        <form
          className="intelligence-form"
          onSubmit={(event) => {
            event.preventDefault()
            send.mutate(message)
          }}
        >
          <label className="form-field">
            Сообщение
            <textarea
              required
              maxLength={10000}
              rows={4}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
            />
          </label>
          <label>
            <input
              type="checkbox"
              checked={includeCase}
              onChange={(event) => setIncludeCase(event.target.checked)}
            />{' '}
            Передать провайдеру выборку объектов, связей и заметок дела
          </label>
          <Button type="submit" disabled={send.isPending || !message.trim()}>
            {send.isPending ? 'Ожидание ответа…' : 'Отправить'}
          </Button>
          {send.isError && (
            <p role="alert" className="error-text">
              {send.error.message}
            </p>
          )}
        </form>
      </section>
      <Agents caseId={caseId} />
    </>
  )
}
