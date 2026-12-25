import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button } from '../ui/button'
import { api, type Task } from './api'

const labels: Record<string, string> = {
  queued: 'В очереди',
  running: 'Выполняется',
  completed: 'Завершена',
  failed: 'Ошибка',
  cancelled: 'Отменена',
  interrupted: 'Прервана',
}

function TaskLogs({ caseId, taskId }: { caseId: string; taskId: string }) {
  const logs = useQuery({
    queryKey: ['task-logs', caseId, taskId],
    queryFn: () =>
      api<{ id: string; message: string; created_at: string }[]>(
        'cases/' + caseId + '/tasks/' + taskId + '/logs',
      ),
    refetchInterval: 2000,
  })
  if (logs.isPending) return <p role="status">Загрузка журнала…</p>
  if (logs.isError) return <p role="alert">{logs.error.message}</p>
  return (
    <ul>
      {logs.data.map((entry) => (
        <li key={entry.id}>
          {new Date(entry.created_at).toLocaleTimeString()} · {entry.message}
        </li>
      ))}
    </ul>
  )
}

function TaskHistory({ caseId, taskId }: { caseId: string; taskId: string }) {
  const [open, setOpen] = useState(false)
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Журнал выполнения</summary>
      {open && <TaskLogs caseId={caseId} taskId={taskId} />}
    </details>
  )
}

export function Tasks({ caseId }: { caseId: string }) {
  const cache = useQueryClient()
  const completed = useRef(new Set<string>())
  const query = useQuery({
    queryKey: ['tasks', caseId],
    queryFn: () => api<Task[]>('cases/' + caseId + '/tasks'),
    refetchInterval: 10000,
  })
  useEffect(() => {
    let active = true
    let socket: WebSocket | undefined
    let retry: number | undefined
    function connect() {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      socket = new WebSocket(
        protocol +
          '//' +
          window.location.host +
          '/api/v1/cases/' +
          caseId +
          '/tasks/stream',
      )
      socket.onmessage = () => {
        void cache.invalidateQueries({ queryKey: ['tasks', caseId] })
      }
      socket.onclose = () => {
        if (active) retry = window.setTimeout(connect, 3000)
      }
    }
    const start = window.setTimeout(connect, 0)
    return () => {
      active = false
      window.clearTimeout(start)
      window.clearTimeout(retry)
      if (socket?.readyState === WebSocket.OPEN) socket.close()
      else if (socket?.readyState === WebSocket.CONNECTING) {
        socket.onopen = () => socket?.close()
      }
    }
  }, [cache, caseId])
  const action = useMutation({
    mutationFn: ({
      id,
      operation,
    }: {
      id: string
      operation: 'cancel' | 'retry'
    }) =>
      api<Task>('cases/' + caseId + '/tasks/' + id + '/' + operation, {
        method: 'POST',
      }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['tasks', caseId] }),
  })
  useEffect(() => {
    if (!query.data) return
    const next = new Set(
      query.data
        .filter((task) => task.status === 'completed')
        .map((task) => task.id),
    )
    if ([...next].some((id) => !completed.current.has(id))) {
      void cache.invalidateQueries({
        queryKey: ['intelligence', 'observations', caseId],
      })
      void cache.invalidateQueries({ queryKey: ['ai-runs', caseId] })
    }
    completed.current = next
  }, [query.data, cache, caseId])
  return (
    <section className="record-panel">
      <h2>Задачи исследования</h2>
      {query.isPending ? (
        <p role="status">Загрузка задач…</p>
      ) : query.isError ? (
        <p role="alert" className="error-text">
          {query.error.message}
        </p>
      ) : query.data.length === 0 ? (
        <p className="muted">Задач пока нет.</p>
      ) : (
        <div className="record-list">
          {query.data.map((task) => (
            <article className="record-row" key={task.id}>
              <div className="record-info">
                <strong>
                  {task.module} · {labels[task.status] ?? task.status}
                </strong>
                <p>
                  {new Date(task.created_at).toLocaleString()} · Попыток:{' '}
                  {task.attempts}
                </p>
                {task.error && <p className="error-text">{task.error}</p>}
                <TaskHistory caseId={caseId} taskId={task.id} />
              </div>
              {['queued', 'running'].includes(task.status) && (
                <Button
                  variant="outline"
                  disabled={action.isPending}
                  onClick={() =>
                    action.mutate({ id: task.id, operation: 'cancel' })
                  }
                >
                  Отменить
                </Button>
              )}
              {['failed', 'cancelled', 'interrupted'].includes(task.status) && (
                <Button
                  variant="outline"
                  disabled={action.isPending}
                  onClick={() =>
                    action.mutate({ id: task.id, operation: 'retry' })
                  }
                >
                  Повторить
                </Button>
              )}
            </article>
          ))}
        </div>
      )}
      {action.isError && (
        <p role="alert" className="error-text">
          {action.error.message}
        </p>
      )}
    </section>
  )
}
