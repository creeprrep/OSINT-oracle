import { useQuery } from '@tanstack/react-query'

interface Summary {
  entities: number
  verified_entities: number
  relations: number
  notes: number
  events: number
}

export function CaseOverview({
  caseId,
  description,
  goal,
  tags,
}: {
  caseId: string
  description: unknown
  goal: unknown
  tags: unknown
}) {
  const summary = useQuery({
    queryKey: ['records', 'summary', caseId],
    queryFn: async (): Promise<Summary> => {
      const response = await fetch('/api/v1/cases/' + caseId + '/summary')
      if (!response.ok) throw new Error('Не удалось загрузить статистику дела')
      return response.json() as Promise<Summary>
    },
  })
  return (
    <section className="case-overview">
      {Boolean(description) && (
        <p>
          <strong>Описание</strong> · {String(description)}
        </p>
      )}
      {Boolean(goal) && (
        <p>
          <strong>Цель</strong> · {String(goal)}
        </p>
      )}
      {Array.isArray(tags) && tags.length > 0 && (
        <p className="muted">Теги · {tags.join(', ')}</p>
      )}
      {summary.isPending ? (
        <p role="status">Загрузка статистики…</p>
      ) : summary.isError ? (
        <p role="alert">
          {summary.error.message}{' '}
          <button onClick={() => void summary.refetch()}>Повторить</button>
        </p>
      ) : (
        <div className="summary-grid">
          {(
            [
              ['Объекты', summary.data.entities],
              ['Подтверждено', summary.data.verified_entities],
              ['Связи', summary.data.relations],
              ['Заметки', summary.data.notes],
              ['События', summary.data.events],
            ] as const
          ).map(([name, count]) => (
            <div className="scope-box" key={name}>
              <span>{name}</span>
              <strong>{count}</strong>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
