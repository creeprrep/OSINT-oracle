import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Task } from '../intelligence/api'
import { Tasks } from '../intelligence/Tasks'
import { Button } from '../ui/button'

type Agent = { name: string; description: string }
type AgentRun = {
  id: string
  agent: string
  instruction: string
  created_at: string
  review_status: 'pending' | 'accepted' | 'rejected'
  graph_applied_at?: string | null
  result: {
    summary: string
    findings: string[]
    limitations: string[]
    source_ids?: string[]
    proposed_entities?: {
      id: string
      type: string
      value: string
      explanation: string
    }[]
    proposed_relations?: {
      source: string
      target: string
      type: string
      explanation: string
    }[]
  }
}

const titles: Record<string, string> = {
  workflow: 'Все роли по порядку',
  coordinator: 'Координатор',
  analysis: 'Анализ',
  verification: 'AI-проверка',
  graph: 'Граф',
  report: 'Отчёт',
}

type Source = {
  id: string
  kind: 'entity' | 'relation' | 'note' | 'unavailable'
  fields: Record<string, string>
}

export function SourceRecords({
  caseId,
  path,
}: {
  caseId: string
  path: string
}) {
  const [open, setOpen] = useState(false)
  const sources = useQuery({
    queryKey: ['ai-sources', caseId, path],
    queryFn: () => api<Source[]>(`cases/${caseId}/ai/${path}/sources`),
    enabled: open,
  })
  const labels: Record<string, string> = {
    type: 'Тип',
    value: 'Значение',
    source: 'Источник',
    verification: 'Статус проверки',
    source_id: 'Начальный объект',
    target_id: 'Конечный объект',
    explanation: 'Обоснование',
    title: 'Название',
    body: 'Содержание',
  }
  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Записи дела, указанные моделью</summary>
      <p className="muted">
        Ссылки требуют проверки и не подтверждают выводы автоматически. Показано
        текущее состояние записей, которое могло измениться после анализа.
      </p>
      {sources.isPending ? (
        <p role="status">Загрузка записей…</p>
      ) : sources.isError ? (
        <p role="alert" className="error-text">
          Не удалось загрузить записи. Закройте и откройте список повторно.
        </p>
      ) : (
        <ul>
          {sources.data.map((source) => (
            <li key={source.id}>
              <strong>
                {
                  {
                    entity: 'Объект',
                    relation: 'Связь',
                    note: 'Заметка',
                    unavailable: 'Запись недоступна',
                  }[source.kind]
                }
              </strong>
              <p className="muted">{source.id}</p>
              {Object.entries(source.fields).map(([key, value]) => (
                <p key={key} className="assistant-message">
                  <strong>{labels[key] ?? key}:</strong> {value || '—'}
                </p>
              ))}
            </li>
          ))}
        </ul>
      )}
    </details>
  )
}

export function Agents({ caseId }: { caseId: string }) {
  const [name, setName] = useState('analysis')
  const [instruction, setInstruction] = useState('')
  const [includeCase, setIncludeCase] = useState(false)
  const cache = useQueryClient()
  const base = 'cases/' + caseId + '/ai/'
  const agents = useQuery({
    queryKey: ['ai-agents', caseId],
    queryFn: () => api<Agent[]>(base + 'agents'),
  })
  const history = useQuery({
    queryKey: ['ai-runs', caseId],
    queryFn: () => api<AgentRun[]>(base + 'agent-runs'),
  })
  const run = useMutation({
    mutationFn: (text: string) =>
      api<Task>('cases/' + caseId + '/tasks/agent/' + name, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction: text, include_case: includeCase }),
      }),
    onSuccess: async (_result, submitted) => {
      setInstruction((current) => (current === submitted ? '' : current))
      await cache.invalidateQueries({ queryKey: ['tasks', caseId] })
    },
  })
  const review = useMutation({
    mutationFn: ({
      id,
      status,
    }: {
      id: string
      status: 'accepted' | 'rejected'
    }) =>
      api<AgentRun>(base + 'agent-runs/' + id + '/review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['ai-runs', caseId] }),
  })
  const apply = useMutation({
    mutationFn: (id: string) =>
      api<AgentRun>(base + 'agent-runs/' + id + '/apply-graph', {
        method: 'POST',
      }),
    onSuccess: async () => {
      await Promise.all([
        cache.invalidateQueries({ queryKey: ['ai-runs', caseId] }),
        cache.invalidateQueries({ queryKey: ['records'] }),
        cache.invalidateQueries({ queryKey: ['graph', caseId] }),
        cache.invalidateQueries({ queryKey: ['graph-events', caseId] }),
      ])
    },
  })
  return (
    <section className="record-panel">
      <h2>Анализ с AI</h2>
      <p className="muted">
        Переданный текст отправляется провайдеру. Результат требует проверки и
        не изменяет дело.
      </p>
      <p className="muted">
        AI-проверка может содержать ошибки и не подтверждает выводы. Сверьте
        утверждения с источниками самостоятельно.
      </p>
      {agents.isPending ? (
        <p role="status">Загрузка ролей…</p>
      ) : agents.isError ? (
        <p role="alert" className="error-text">
          {agents.error.message}
        </p>
      ) : (
        <form
          className="intelligence-form"
          onSubmit={(event) => {
            event.preventDefault()
            run.mutate(instruction)
          }}
        >
          <label className="form-field">
            Роль
            <select
              value={name}
              onChange={(event) => setName(event.target.value)}
            >
              {agents.data.map((agent) => (
                <option value={agent.name} key={agent.name}>
                  {titles[agent.name] ?? agent.name}
                </option>
              ))}
            </select>
          </label>
          <p className="muted">
            {agents.data.find((agent) => agent.name === name)?.description}
          </p>
          <label className="form-field">
            Текст для анализа
            <textarea
              required
              maxLength={10000}
              rows={5}
              value={instruction}
              onChange={(event) => setInstruction(event.target.value)}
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
          <Button type="submit" disabled={run.isPending || !instruction.trim()}>
            {run.isPending ? 'Анализ…' : 'Запустить анализ'}
          </Button>
          {run.isError && (
            <p role="alert" className="error-text">
              {run.error.message}
            </p>
          )}
        </form>
      )}
      <div className="section-heading">
        <h3>Результаты анализа</h3>
      </div>
      {review.isError && (
        <p role="alert" className="error-text">
          {review.error.message}
        </p>
      )}
      {apply.isError && (
        <p role="alert" className="error-text">
          {apply.error.message}
        </p>
      )}
      <Tasks caseId={caseId} />
      {history.isPending ? (
        <p role="status">Загрузка результатов…</p>
      ) : history.isError ? (
        <p role="alert" className="error-text">
          {history.error.message}
        </p>
      ) : history.data.length === 0 ? (
        <p className="muted">Результатов пока нет.</p>
      ) : (
        <div className="record-list">
          {history.data.map((entry) => (
            <details className="observation" key={entry.id}>
              <summary>
                <strong>{titles[entry.agent] ?? entry.agent}</strong> ·{' '}
                {new Date(entry.created_at).toLocaleString()}
              </summary>
              <p className="muted">
                {
                  {
                    pending: 'Ожидает проверки',
                    accepted: 'Проверено человеком',
                    rejected: 'Отклонено',
                  }[entry.review_status]
                }
              </p>
              <p className="assistant-message">{entry.result.summary}</p>
              {entry.result.findings.length > 0 && (
                <>
                  <h4>Выводы</h4>
                  <ul>
                    {entry.result.findings.map((item, index) => (
                      <li key={index}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
              {entry.result.limitations.length > 0 && (
                <>
                  <h4>Ограничения</h4>
                  <ul>
                    {entry.result.limitations.map((item, index) => (
                      <li key={index}>{item}</li>
                    ))}
                  </ul>
                </>
              )}
              {((entry.result.proposed_entities?.length ?? 0) > 0 ||
                (entry.result.proposed_relations?.length ?? 0) > 0) && (
                <section>
                  <h4>Предложения для графа</h4>
                  <p className="muted">
                    Проверьте основания предложений перед добавлением. Новые
                    записи будут иметь статус «Не проверено».
                  </p>
                  {(entry.result.source_ids?.length ?? 0) === 0 && (
                    <p className="muted">
                      Модель не указала записи дела в качестве источников.
                      Проверьте основания предложений самостоятельно.
                    </p>
                  )}
                  {(entry.result.proposed_entities?.length ?? 0) > 0 && (
                    <>
                      <h5>Объекты</h5>
                      <ul>
                        {entry.result.proposed_entities?.map((entity) => (
                          <li key={entity.id}>
                            <strong>
                              {entity.id}: {entity.type} — {entity.value}
                            </strong>
                            <p className="assistant-message">
                              {entity.explanation}
                            </p>
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                  {(entry.result.proposed_relations?.length ?? 0) > 0 && (
                    <>
                      <h5>Связи</h5>
                      <ul>
                        {entry.result.proposed_relations?.map(
                          (relation, index) => (
                            <li key={index}>
                              <strong>
                                {relation.source} → {relation.target} (
                                {relation.type})
                              </strong>
                              <p className="assistant-message">
                                {relation.explanation}
                              </p>
                            </li>
                          ),
                        )}
                      </ul>
                    </>
                  )}
                </section>
              )}
              {entry.agent === 'graph' &&
                (entry.result.proposed_entities?.length ?? 0) === 0 &&
                (entry.result.proposed_relations?.length ?? 0) === 0 && (
                  <p className="muted">Объекты и связи не предложены.</p>
                )}
              {entry.graph_applied_at && (
                <p className="muted">Предложения добавлены в граф.</p>
              )}
              {entry.agent === 'graph' &&
                entry.review_status === 'accepted' &&
                !entry.graph_applied_at &&
                ((entry.result.proposed_entities?.length ?? 0) > 0 ||
                  (entry.result.proposed_relations?.length ?? 0) > 0) && (
                  <Button
                    variant="outline"
                    disabled={apply.isPending}
                    onClick={() => apply.mutate(entry.id)}
                  >
                    {apply.isPending && apply.variables === entry.id
                      ? 'Добавление…'
                      : 'Добавить все предложения в граф'}
                  </Button>
                )}
              {(entry.result.source_ids?.length ?? 0) > 0 && (
                <SourceRecords
                  caseId={caseId}
                  path={`agent-runs/${entry.id}`}
                />
              )}
              <details>
                <summary>Исходный текст</summary>
                <p className="assistant-message">{entry.instruction}</p>
              </details>
              {entry.review_status === 'pending' && (
                <div className="actions">
                  <Button
                    variant="outline"
                    disabled={review.isPending}
                    onClick={() =>
                      review.mutate({ id: entry.id, status: 'accepted' })
                    }
                  >
                    Отметить проверенным
                  </Button>
                  <Button
                    variant="outline"
                    disabled={review.isPending}
                    onClick={() =>
                      review.mutate({ id: entry.id, status: 'rejected' })
                    }
                  >
                    Отклонить
                  </Button>
                </div>
              )}
            </details>
          ))}
        </div>
      )}
    </section>
  )
}
