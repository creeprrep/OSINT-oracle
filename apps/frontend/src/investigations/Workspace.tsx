import { lazy, Suspense, useState } from 'react'
import { Button } from '../ui/button'
import {
  type EditableResource,
  type RecordData,
  type Resource,
  useDeleteRecord,
  useRecord,
  useRecords,
} from './api'
import { entityTypes, label } from './fields'
import { MergeDialog } from './MergeDialog'
import { CaseOverview } from './CaseOverview'
import { IntelligencePanel } from '../intelligence/Intelligence'
import { RecordEditor } from './RecordEditor'
import { Assistant } from '../ai/Assistant'

const GraphWorkspace = lazy(() =>
  import('../graph/GraphExplorer').then((module) => ({
    default: module.GraphWorkspace,
  })),
)

const tabs: {
  id: Exclude<Resource, 'cases'> | 'overview' | 'intelligence' | 'graph' | 'ai'
  title: string
}[] = [
  { id: 'overview', title: 'Обзор' },
  { id: 'intelligence', title: 'Исследования' },
  { id: 'graph', title: 'Граф' },
  { id: 'ai', title: 'AI-помощник' },
  { id: 'entities', title: 'Объекты' },
  { id: 'relations', title: 'Связи' },
  { id: 'notes', title: 'Заметки' },
  { id: 'events', title: 'Журнал' },
]

function recordTitle(record: RecordData) {
  return String(
    record.title ||
      record.display_name ||
      record.value ||
      record.type ||
      record.kind ||
      record.id,
  )
}

function RecordList({
  resource,
  caseId,
}: {
  resource: Resource
  caseId?: string
}) {
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<RecordData | 'new' | null>(null)
  const [failure, setFailure] = useState('')
  const [search, setSearch] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [entityType, setEntityType] = useState('')
  const [merging, setMerging] = useState<RecordData | null>(null)
  const query = useRecords(resource, caseId, offset, true, search, entityType)
  const editable = resource !== 'events'
  const remove = useDeleteRecord(editable ? resource : 'notes', caseId)
  const singular = {
    cases: 'дело',
    entities: 'объект',
    relations: 'связь',
    notes: 'заметку',
    events: 'событие',
  }
  return (
    <section className="record-panel">
      <div className="panel-heading">
        <h2>
          {
            {
              cases: 'Расследования',
              entities: 'Объекты',
              relations: 'Связи',
              notes: 'Заметки',
              events: 'Журнал',
            }[resource]
          }
        </h2>
        {editable && (
          <Button onClick={() => setEditing('new')}>
            Добавить {singular[resource]}
          </Button>
        )}
      </div>
      {resource === 'entities' && (
        <form
          className="actions"
          onSubmit={(event) => {
            event.preventDefault()
            setOffset(0)
            setSearch(searchInput)
          }}
        >
          <input
            className="search-input"
            aria-label="Поиск объектов"
            placeholder="Поиск объектов"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
          <select
            className="search-input"
            aria-label="Тип объекта"
            value={entityType}
            onChange={(event) => {
              setEntityType(event.target.value)
              setOffset(0)
            }}
          >
            <option value="">Все типы</option>
            {entityTypes.map((type) => (
              <option key={type} value={type}>
                {label(type)}
              </option>
            ))}
          </select>
          <Button type="submit" variant="outline">
            Найти
          </Button>
        </form>
      )}
      {query.isPending ? (
        <p role="status">Загрузка…</p>
      ) : query.isError ? (
        <p role="alert" className="error-text">
          {query.error.message}{' '}
          <button onClick={() => void query.refetch()}>Повторить</button>
        </p>
      ) : query.data.length === 0 ? (
        <p className="muted">Записей пока нет.</p>
      ) : (
        <div className="record-list">
          {query.data.map((record) => (
            <article className="record-row" key={record.id}>
              <div className="record-info">
                {resource === 'cases' ? (
                  <a href={'#/cases/' + record.id}>{recordTitle(record)}</a>
                ) : (
                  <strong>
                    {resource === 'events'
                      ? String(record.kind)
                      : recordTitle(record)}
                  </strong>
                )}
                <p>
                  {resource === 'cases'
                    ? label(String(record.status)) +
                      ' · ' +
                      label(String(record.priority))
                    : resource === 'relations'
                      ? String(record.source_id) +
                        ' → ' +
                        String(record.target_id)
                      : resource === 'events'
                        ? String(record.created_at)
                        : String(
                            record.description ||
                              record.body ||
                              record.type ||
                              '',
                          )}
                </p>
              </div>
              {editable && (
                <div className="actions">
                  {resource === 'entities' && caseId && (
                    <Button
                      variant="outline"
                      onClick={() => setMerging(record)}
                    >
                      Объединить
                    </Button>
                  )}
                  <Button variant="outline" onClick={() => setEditing(record)}>
                    Изменить
                  </Button>
                  <Button
                    variant="outline"
                    disabled={remove.isPending}
                    onClick={() => {
                      if (
                        !window.confirm(
                          'Удалить запись' +
                            (resource === 'cases'
                              ? ' со всеми данными дела'
                              : '') +
                            '?',
                        )
                      )
                        return
                      setFailure('')
                      remove.mutate(record.id, {
                        onError: (error) => setFailure(error.message),
                      })
                    }}
                  >
                    Удалить
                  </Button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
      {failure && (
        <p role="alert" className="error-text">
          {failure}
        </p>
      )}
      <div className="actions pagination">
        <Button
          variant="outline"
          disabled={offset === 0}
          onClick={() => setOffset(Math.max(0, offset - 100))}
        >
          Назад
        </Button>
        <Button
          variant="outline"
          disabled={!query.data || query.data.length < 100}
          onClick={() => setOffset(offset + 100)}
        >
          Далее
        </Button>
      </div>
      {merging && caseId && (
        <MergeDialog
          caseId={caseId}
          record={merging}
          onClose={() => setMerging(null)}
        />
      )}
      {editing && editable && (
        <RecordEditor
          resource={resource}
          caseId={caseId}
          record={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </section>
  )
}

export function CasesPage() {
  return <RecordList resource="cases" />
}

export function Workspace({
  caseId,
  tab,
}: {
  caseId: string
  tab:
    | Exclude<EditableResource, 'cases'>
    | 'events'
    | 'overview'
    | 'intelligence'
    | 'graph'
    | 'ai'
}) {
  const query = useRecord('cases', caseId)
  const [editing, setEditing] = useState(false)
  if (query.isPending) return <p role="status">Загрузка дела…</p>
  if (query.isError)
    return (
      <p role="alert" className="error-text">
        {query.error.message} <a href="#/cases">К расследованиям</a>
      </p>
    )
  return (
    <>
      <a className="back-link" href="#/cases">
        ← Расследования
      </a>
      <div className="panel-heading workspace-heading">
        <div>
          <h1>{String(query.data.title)}</h1>
          <p className="muted">
            {label(String(query.data.status))} ·{' '}
            {label(String(query.data.priority))}
          </p>
        </div>
        <Button variant="outline" onClick={() => setEditing(true)}>
          Изменить дело
        </Button>
      </div>
      {Boolean(query.data.scope) && (
        <p className="scope-box">
          Область исследования · {String(query.data.scope)}
        </p>
      )}
      <nav className="workspace-tabs" aria-label="Разделы дела">
        {tabs.map((entry) => (
          <a
            key={entry.id}
            href={'#/cases/' + caseId + '/' + entry.id}
            aria-current={tab === entry.id ? 'page' : undefined}
          >
            {entry.title}
          </a>
        ))}
      </nav>
      {tab === 'overview' ? (
        <CaseOverview
          caseId={caseId}
          description={query.data.description}
          goal={query.data.goal}
          tags={query.data.tags}
        />
      ) : tab === 'ai' ? (
        <Assistant caseId={caseId} />
      ) : tab === 'graph' ? (
        <Suspense fallback={<p role="status">Загрузка графа…</p>}>
          <GraphWorkspace caseId={caseId} />
        </Suspense>
      ) : tab === 'intelligence' ? (
        <IntelligencePanel caseId={caseId} />
      ) : (
        <RecordList key={caseId + tab} resource={tab} caseId={caseId} />
      )}
      {editing && (
        <RecordEditor
          resource="cases"
          record={query.data}
          onClose={() => setEditing(false)}
        />
      )}
    </>
  )
}
