import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Focus, Maximize2, Minus, Plus, Save } from 'lucide-react'
import { Button } from '../ui/button'
import {
  useDeleteRecord,
  type RecordData,
  useRecords,
} from '../investigations/api'
import { RecordEditor } from '../investigations/RecordEditor'
import { entityTypes, label, relationTypes } from '../investigations/fields'
import {
  graphRequest,
  useGraph,
  type Graph,
  type GraphEvent,
  type LayoutEntry,
  type LayoutVersion,
} from './api'
import {
  GraphCanvas,
  type CanvasHandle,
  type GraphContext,
  type GraphLayout,
} from './GraphCanvas'
import {
  emptyFilters,
  entityLabel,
  restorePositions,
  visibleGraph,
  type Filters,
} from './graphData'
import './graph.css'
import { readPreferences, writePreferences } from './preferences'

function download(content: Blob, filename: string) {
  const url = URL.createObjectURL(content)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function eventLabel(kind: string) {
  const names: Record<string, string> = {
    'entity.created': 'Объект добавлен',
    'entity.updated': 'Объект изменён',
    'entity.deleted': 'Объект удалён',
    'entity.merged': 'Объект объединён',
    'relation.created': 'Связь добавлена',
    'relation.updated': 'Связь изменена',
    'relation.deleted': 'Связь удалена',
    'graph.layout_saved': 'Раскладка сохранена',
  }
  return names[kind] ?? kind
}

export function GraphLanding() {
  const [offset, setOffset] = useState(0)
  const cases = useRecords('cases', undefined, offset)
  return (
    <section className="record-panel">
      <h1>Graph Explorer</h1>
      <p className="muted">Выберите расследование для просмотра графа.</p>
      {cases.isPending ? (
        <p role="status">Загрузка дел…</p>
      ) : cases.isError ? (
        <p role="alert" className="error-text">
          {cases.error.message}{' '}
          <button onClick={() => void cases.refetch()}>Повторить</button>
        </p>
      ) : cases.data.length === 0 ? (
        <p>
          Дел пока нет.{' '}
          <a className="back-link" href="#/cases">
            Создать дело
          </a>
        </p>
      ) : (
        <div className="record-list">
          {cases.data.map((record) => (
            <article className="record-row" key={record.id}>
              <strong>{String(record.title)}</strong>
              <Button asChild variant="outline">
                <a href={'#/cases/' + record.id + '/graph'}>Открыть граф</a>
              </Button>
            </article>
          ))}
        </div>
      )}
      <div className="actions pagination">
        <Button
          variant="outline"
          disabled={!offset}
          onClick={() => setOffset(Math.max(0, offset - 100))}
        >
          Назад
        </Button>
        <Button
          variant="outline"
          disabled={!cases.data || cases.data.length < 100}
          onClick={() => setOffset(offset + 100)}
        >
          Далее
        </Button>
      </div>
    </section>
  )
}

function History({
  caseId,
  onRestore,
}: {
  caseId: string
  onRestore: (version: LayoutVersion) => void
}) {
  const [offset, setOffset] = useState(0)
  const [eventOffset, setEventOffset] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const layouts = useQuery({
    queryKey: ['graph-history', caseId, offset],
    queryFn: () =>
      graphRequest<LayoutEntry[]>(
        caseId + '/graph/layouts?limit=20&offset=' + offset,
      ),
  })
  const events = useQuery({
    queryKey: ['graph-events', caseId, eventOffset],
    queryFn: () =>
      graphRequest<GraphEvent[]>(
        caseId + '/graph/events?limit=30&offset=' + eventOffset,
      ),
  })
  async function restore(revision: number) {
    setError('')
    setLoading(true)
    try {
      onRestore(
        await graphRequest<LayoutVersion>(
          caseId + '/graph/layouts/' + revision,
        ),
      )
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : 'Не удалось восстановить раскладку',
      )
    } finally {
      setLoading(false)
    }
  }
  return (
    <section className="graph-history">
      <h3>История раскладок</h3>
      {layouts.isPending ? (
        <p role="status">Загрузка…</p>
      ) : layouts.isError ? (
        <p role="alert">{layouts.error.message}</p>
      ) : layouts.data.length === 0 ? (
        <p className="muted">Сохранённых раскладок пока нет.</p>
      ) : (
        layouts.data.map((entry) => (
          <div className="graph-history-row" key={entry.revision}>
            <span>
              Версия {entry.revision} ·{' '}
              {new Date(entry.created_at).toLocaleString('ru-RU')}
            </span>
            <Button
              variant="outline"
              disabled={loading}
              onClick={() => void restore(entry.revision)}
            >
              Восстановить
            </Button>
          </div>
        ))
      )}
      <div className="actions">
        <Button
          variant="outline"
          disabled={!offset}
          onClick={() => setOffset(Math.max(0, offset - 20))}
        >
          Назад
        </Button>
        <Button
          variant="outline"
          disabled={!layouts.data || layouts.data.length < 20}
          onClick={() => setOffset(offset + 20)}
        >
          Далее
        </Button>
      </div>
      {error && (
        <p role="alert" className="error-text">
          {error}
        </p>
      )}
      <h3>Изменения объектов и связей</h3>
      {events.isPending ? (
        <p role="status">Загрузка…</p>
      ) : events.isError ? (
        <p role="alert">{events.error.message}</p>
      ) : events.data.length === 0 ? (
        <p className="muted">Изменений пока нет.</p>
      ) : (
        <ul>
          {events.data.map((event) => (
            <li key={event.id}>
              {eventLabel(event.kind)} ·{' '}
              {new Date(event.created_at).toLocaleString('ru-RU')}
              {event.details && (
                <details>
                  <summary>Изменения</summary>
                  <pre>{JSON.stringify(event.details, null, 2)}</pre>
                </details>
              )}
            </li>
          ))}
        </ul>
      )}
      <div className="actions">
        <Button
          variant="outline"
          disabled={!eventOffset}
          onClick={() => setEventOffset(Math.max(0, eventOffset - 30))}
        >
          Назад
        </Button>
        <Button
          variant="outline"
          disabled={!events.data || events.data.length < 30}
          onClick={() => setEventOffset(eventOffset + 30)}
        >
          Далее
        </Button>
      </div>
    </section>
  )
}

type Editing = {
  resource: 'entities' | 'relations'
  record?: RecordData
  initial?: RecordData
}

function GraphEditor({
  caseId,
  graph,
  refresh,
}: {
  caseId: string
  graph: Graph
  refresh: () => Promise<Graph | undefined>
}) {
  const cache = useQueryClient()
  const canvas = useRef<CanvasHandle>(null)
  const stage = useRef<HTMLDivElement>(null)
  const grid = useRef<HTMLDivElement>(null)
  const changeVersion = useRef(0)
  const [preferences] = useState(() => readPreferences(caseId))
  const [filters, setFilters] = useState<Filters>(() => ({
    ...emptyFilters,
    entityType: preferences.entityType,
    relationType: preferences.relationType,
    minConfidence: preferences.minConfidence,
  }))
  const [selected, setSelected] = useState<string[]>([])
  const [focused, setFocused] = useState<string | null>(null)
  const [context, setContext] = useState<GraphContext | null>(null)
  const [editing, setEditing] = useState<Editing | null>(null)
  const [dirty, setDirty] = useState(false)
  const [revision, setRevision] = useState(graph.revision)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [history, setHistory] = useState(false)
  const [layout, setLayout] = useState<GraphLayout>(preferences.layout)
  const [panelWidth, setPanelWidth] = useState(preferences.panelWidth)
  const [addSelection, setAddSelection] = useState(false)
  const [generation, setGeneration] = useState(0)
  const removeEntity = useDeleteRecord('entities', caseId)
  const removeRelation = useDeleteRecord('relations', caseId)
  const visible = useMemo(() => visibleGraph(graph, filters), [graph, filters])
  const entitiesById = useMemo(
    () => new Map(graph.entities.map((entry) => [entry.id, entry])),
    [graph],
  )
  const entity = focused ? entitiesById.get(focused) : undefined
  const relation = graph.relations.find((entry) => entry.id === focused)
  const selectedEntities = selected.filter((id) => entitiesById.has(id))
  const onSelection = useCallback((ids: string[], focus: string | null) => {
    setSelected(ids)
    setFocused(focus)
    setContext(null)
  }, [])
  const onContext = useCallback(
    (value: GraphContext) => setContext(value.id ? value : null),
    [],
  )
  const onChange = useCallback(() => {
    changeVersion.current += 1
    setDirty(true)
    setMessage('')
  }, [])

  useEffect(() => {
    writePreferences(caseId, {
      entityType: filters.entityType,
      relationType: filters.relationType,
      minConfidence: filters.minConfidence,
      layout,
      panelWidth,
    })
  }, [
    caseId,
    filters.entityType,
    filters.relationType,
    filters.minConfidence,
    layout,
    panelWidth,
  ])

  useEffect(() => {
    if (!dirty) return
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  async function save() {
    if (!canvas.current || saving) return
    setSaving(true)
    setMessage('')
    try {
      const savedChange = changeVersion.current
      const state = canvas.current.snapshot()
      const version = await graphRequest<LayoutVersion>(
        caseId + '/graph/layouts',
        {
          method: 'POST',
          body: JSON.stringify({ ...state, expected_revision: revision }),
        },
      )
      setRevision(version.revision)
      const changed = savedChange !== changeVersion.current
      setDirty(changed)
      setMessage(
        changed
          ? 'Раскладка сохранена. Есть новые изменения.'
          : 'Раскладка сохранена',
      )
      cache.setQueryData<Graph>(['graph', caseId], (previous) =>
        previous ? { ...previous, ...version } : previous,
      )
      await cache.invalidateQueries({ queryKey: ['graph-history', caseId] })
      await cache.invalidateQueries({ queryKey: ['graph-events', caseId] })
    } catch (failure) {
      setMessage(
        failure instanceof Error
          ? failure.message
          : 'Не удалось сохранить раскладку',
      )
    } finally {
      setSaving(false)
    }
  }

  async function reload() {
    if (
      dirty &&
      !window.confirm(
        'Отменить несохранённую раскладку и загрузить сохранённую?',
      )
    )
      return
    const latest = await refresh()
    if (!latest) {
      setMessage('Не удалось обновить граф')
      return
    }
    setRevision(latest.revision)
    setDirty(false)
    setMessage('Граф обновлён')
    setGeneration((value) => value + 1)
    setSelected([])
    setFocused(null)
  }

  async function refreshAfterEdit() {
    if (!(await refresh()))
      setMessage(
        'Изменения сохранены, но граф не удалось обновить. Повторите обновление.',
      )
  }

  function edit(id: string, kind: 'entity' | 'relation') {
    const record =
      kind === 'entity'
        ? graph.entities.find((entry) => entry.id === id)
        : graph.relations.find((entry) => entry.id === id)
    if (record)
      setEditing({
        resource: kind === 'entity' ? 'entities' : 'relations',
        record,
      })
    setContext(null)
  }
  function connect(source: string, target: string) {
    setEditing({
      resource: 'relations',
      initial: { id: '', source_id: source, target_id: target },
    })
    setContext(null)
  }
  function erase(id: string, kind: 'entity' | 'relation') {
    setContext(null)
    if (
      !window.confirm(
        kind === 'entity' ? 'Удалить объект и его связи?' : 'Удалить связь?',
      )
    )
      return
    const mutation = kind === 'entity' ? removeEntity : removeRelation
    mutation.mutate(id, {
      onSuccess: () => {
        void refreshAfterEdit()
        setSelected([])
        setFocused(null)
      },
      onError: (failure) => setMessage(failure.message),
    })
  }
  function exportGraph(format: 'json' | 'png') {
    try {
      if (format === 'png') {
        if (canvas.current) download(canvas.current.png(), 'oracle-graph.png')
      } else {
        const positions = canvas.current?.snapshot().positions ?? {}
        download(
          new Blob(
            [
              JSON.stringify(
                {
                  case_id: caseId,
                  entities: visible.entities.map((entry) => ({
                    ...entry,
                    position: positions[entry.id],
                  })),
                  relations: visible.relations,
                },
                null,
                2,
              ),
            ],
            { type: 'application/json' },
          ),
          'oracle-graph.json',
        )
      }
    } catch {
      setMessage('Не удалось экспортировать граф')
    }
  }
  function fullscreen() {
    if (document.fullscreenElement) void document.exitFullscreen()
    else if (stage.current?.requestFullscreen)
      void stage.current
        .requestFullscreen()
        .catch(() => setMessage('Полноэкранный режим недоступен'))
    else setMessage('Полноэкранный режим недоступен')
  }
  const updateFilter = <K extends keyof Filters>(key: K, value: Filters[K]) =>
    setFilters((previous) => ({ ...previous, [key]: value }))

  return (
    <section className="graph-explorer">
      <div className="panel-heading">
        <div>
          <h2>Graph Explorer</h2>
          <p className="muted">
            Объекты: {visible.entities.length} из {graph.entities.length} ·
            Связи: {visible.relations.length}
          </p>
        </div>
        <div className="actions">
          <Button
            variant="outline"
            onClick={() => setEditing({ resource: 'entities' })}
          >
            Добавить объект
          </Button>
          <Button
            variant="outline"
            onClick={() => setHistory(!history)}
            aria-expanded={history}
          >
            История
          </Button>
        </div>
      </div>
      <div className="graph-filters">
        <input
          className="search-input"
          aria-label="Поиск в графе"
          placeholder="Поиск объектов"
          value={filters.search}
          onChange={(event) => updateFilter('search', event.target.value)}
        />
        <select
          className="search-input"
          aria-label="Тип объекта в графе"
          value={filters.entityType}
          onChange={(event) => updateFilter('entityType', event.target.value)}
        >
          <option value="">Все объекты</option>
          {entityTypes.map((type) => (
            <option key={type} value={type}>
              {label(type)}
            </option>
          ))}
        </select>
        <select
          className="search-input"
          aria-label="Тип связи в графе"
          value={filters.relationType}
          onChange={(event) => updateFilter('relationType', event.target.value)}
        >
          <option value="">Все связи</option>
          {relationTypes.map((type) => (
            <option key={type} value={type}>
              {label(type)}
            </option>
          ))}
        </select>
        <label className="graph-confidence">
          Достоверность от
          <input
            type="number"
            min="0"
            max="100"
            value={filters.minConfidence}
            onChange={(event) =>
              updateFilter(
                'minConfidence',
                Math.min(100, Math.max(0, Number(event.target.value))),
              )
            }
          />{' '}
          %
        </label>
        <Button variant="outline" onClick={() => setFilters(emptyFilters)}>
          Сбросить фильтры
        </Button>
      </div>
      <div
        ref={grid}
        className="graph-grid"
        style={{ '--graph-details-width': panelWidth + 'px' } as CSSProperties}
      >
        <div ref={stage} className="graph-panel">
          <div className="graph-toolbar">
            <Button
              variant="outline"
              onClick={() => canvas.current?.zoom(1.25)}
              aria-label="Увеличить"
            >
              <Plus size={16} />
            </Button>
            <Button
              variant="outline"
              onClick={() => canvas.current?.zoom(0.8)}
              aria-label="Уменьшить"
            >
              <Minus size={16} />
            </Button>
            <Button variant="outline" onClick={() => canvas.current?.fit()}>
              <Focus size={16} /> Вместить
            </Button>
            <select
              className="search-input"
              aria-label="Алгоритм расположения"
              value={layout}
              onChange={(event) => setLayout(event.target.value as GraphLayout)}
            >
              <option value="cose">По связям</option>
              <option value="circle">Круг</option>
              <option value="grid">Сетка</option>
              <option value="breadthfirst">По уровням</option>
            </select>
            <Button
              variant="outline"
              onClick={() => canvas.current?.layout(layout)}
            >
              Расположить
            </Button>
            <Button
              variant="outline"
              onClick={fullscreen}
              aria-label="Полноэкранный режим"
            >
              <Maximize2 size={16} />
            </Button>
          </div>
          {visible.entities.length === 0 && (
            <p className="graph-empty" role="status">
              {graph.entities.length
                ? 'По фильтрам ничего не найдено.'
                : 'Добавьте объект, чтобы начать граф.'}
            </p>
          )}
          <GraphCanvas
            key={generation}
            ref={canvas}
            graph={graph}
            filters={filters}
            onSelection={onSelection}
            onContext={onContext}
            onChange={onChange}
          >
            {context && (
              <div
                className="graph-context"
                style={{
                  left: 'clamp(8px, ' + context.x + 'px, calc(100% - 180px))',
                  top: 'clamp(8px, ' + context.y + 'px, calc(100% - 135px))',
                }}
                onKeyDown={(event) => {
                  if (event.key === 'Escape') setContext(null)
                }}
              >
                <button onClick={() => edit(context.id, context.kind)}>
                  Изменить
                </button>
                {context.kind === 'entity' && (
                  <button
                    onClick={() => {
                      updateFilter('neighborsOf', context.id)
                      setContext(null)
                    }}
                  >
                    Показать соседей
                  </button>
                )}
                <button onClick={() => erase(context.id, context.kind)}>
                  Удалить
                </button>
                <button onClick={() => setContext(null)}>Закрыть</button>
              </div>
            )}
          </GraphCanvas>
        </div>
        <div
          className="graph-divider"
          role="separator"
          aria-label="Ширина панели деталей"
          aria-orientation="vertical"
          aria-valuemin={220}
          aria-valuemax={420}
          aria-valuenow={panelWidth}
          tabIndex={0}
          onPointerDown={(event) =>
            event.currentTarget.setPointerCapture(event.pointerId)
          }
          onPointerMove={(event) => {
            if (event.buttons !== 1 || !grid.current) return
            const bounds = grid.current.getBoundingClientRect()
            setPanelWidth(
              Math.round(
                Math.min(420, Math.max(220, bounds.right - event.clientX)),
              ),
            )
          }}
          onKeyDown={(event) => {
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
            event.preventDefault()
            setPanelWidth((width) =>
              Math.min(
                420,
                Math.max(220, width + (event.key === 'ArrowLeft' ? 20 : -20)),
              ),
            )
          }}
        />
        <aside className="graph-details">
          <h3>Детали</h3>
          <select
            className="search-input"
            aria-label="Выбрать объект графа"
            value={entity?.id ?? ''}
            onChange={(event) => {
              if (event.target.value) {
                canvas.current?.select(event.target.value, addSelection)
                canvas.current?.center(event.target.value)
              } else canvas.current?.clear()
            }}
          >
            <option value="">Выбрать объект</option>
            {visible.entities.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {entityLabel(entry)}
              </option>
            ))}
          </select>
          <label className="graph-confidence">
            <input
              type="checkbox"
              checked={addSelection}
              onChange={(event) => setAddSelection(event.target.checked)}
            />{' '}
            Добавлять к выделению
          </label>
          <select
            className="search-input"
            aria-label="Выбрать связь графа"
            value={relation?.id ?? ''}
            onChange={(event) => {
              if (event.target.value) {
                canvas.current?.select(event.target.value)
                canvas.current?.center(event.target.value)
              } else canvas.current?.clear()
            }}
          >
            <option value="">Выбрать связь</option>
            {visible.relations.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {label(entry.type)} ·{' '}
                {entityLabel(entitiesById.get(entry.source_id)!)} →{' '}
                {entityLabel(entitiesById.get(entry.target_id)!)}
              </option>
            ))}
          </select>
          {selected.length > 0 && (
            <p className="muted">Выбрано: {selected.length}</p>
          )}
          {selectedEntities.length === 2 && selected.length === 2 && (
            <Button
              onClick={() => connect(selectedEntities[0], selectedEntities[1])}
            >
              Создать связь
            </Button>
          )}
          {entity ? (
            <>
              <h4>{entityLabel(entity)}</h4>
              <dl>
                <dt>Тип</dt>
                <dd>{label(entity.type)}</dd>
                <dt>Значение</dt>
                <dd>{entity.value}</dd>
                <dt>Достоверность</dt>
                <dd>{entity.confidence}%</dd>
                <dt>Проверка</dt>
                <dd>{label(entity.verification)}</dd>
                {typeof entity.source === 'string' && (
                  <>
                    <dt>Источник</dt>
                    <dd>{entity.source || 'Не указан'}</dd>
                  </>
                )}
                {typeof entity.description === 'string' &&
                  entity.description && (
                    <>
                      <dt>Описание</dt>
                      <dd>{entity.description}</dd>
                    </>
                  )}
              </dl>
              <Button
                variant="outline"
                onClick={() => edit(entity.id, 'entity')}
              >
                Изменить объект
              </Button>
              <Button
                variant="outline"
                onClick={() => updateFilter('neighborsOf', entity.id)}
              >
                Показать соседей
              </Button>
              <Button
                variant="outline"
                onClick={() => erase(entity.id, 'entity')}
              >
                Удалить объект
              </Button>
            </>
          ) : relation ? (
            <>
              <h4>{label(relation.type)}</h4>
              <p>
                {entityLabel(
                  graph.entities.find(
                    (entry) => entry.id === relation.source_id,
                  )!,
                )}{' '}
                {relation.directed ? '→' : '—'}{' '}
                {entityLabel(
                  graph.entities.find(
                    (entry) => entry.id === relation.target_id,
                  )!,
                )}
              </p>
              {typeof relation.explanation === 'string' && (
                <p>{relation.explanation}</p>
              )}
              {typeof relation.source === 'string' && (
                <p className="muted">Источник · {relation.source}</p>
              )}
              <Button
                variant="outline"
                onClick={() => edit(relation.id, 'relation')}
              >
                Изменить связь
              </Button>
              <Button
                variant="outline"
                onClick={() => erase(relation.id, 'relation')}
              >
                Удалить связь
              </Button>
            </>
          ) : (
            <p className="muted">
              Выберите объект или связь. Для выбора нескольких объектов щёлкните
              по ним или выделите область рамкой.
            </p>
          )}
          {selected.length > 0 && (
            <Button variant="outline" onClick={() => canvas.current?.clear()}>
              Снять выделение
            </Button>
          )}
        </aside>
      </div>
      <div className="graph-footer actions">
        <Button
          disabled={
            saving || !graph.entities.length || (!dirty && revision > 0)
          }
          onClick={() => void save()}
        >
          <Save size={16} /> {saving ? 'Сохранение…' : 'Сохранить раскладку'}
        </Button>
        <Button variant="outline" onClick={() => void reload()}>
          Обновить граф
        </Button>
        <Button variant="outline" onClick={() => exportGraph('json')}>
          <Download size={16} /> JSON
        </Button>
        <Button variant="outline" onClick={() => exportGraph('png')}>
          <Download size={16} /> PNG
        </Button>
        <span role="status" className="muted">
          {message ||
            (dirty ? 'Есть несохранённые изменения' : 'Версия ' + revision)}
        </span>
      </div>
      {history && (
        <History
          caseId={caseId}
          onRestore={(version) => {
            canvas.current?.restore(restorePositions(version.state, graph))
            setMessage(
              'Раскладка восстановлена. Сохраните её, чтобы создать новую версию.',
            )
          }}
        />
      )}
      {editing && (
        <RecordEditor
          resource={editing.resource}
          caseId={caseId}
          record={editing.record}
          initial={editing.initial}
          onClose={() => {
            setEditing(null)
            void refreshAfterEdit()
          }}
        />
      )}
    </section>
  )
}

export function GraphWorkspace({ caseId }: { caseId: string }) {
  const query = useGraph(caseId)
  if (query.isPending) return <p role="status">Загрузка графа…</p>
  if (!query.data && query.isError)
    return (
      <p role="alert" className="error-text">
        {query.error.message}{' '}
        <button onClick={() => void query.refetch()}>Повторить</button>
      </p>
    )
  if (!query.data) return null
  return (
    <GraphEditor
      key={caseId}
      caseId={caseId}
      graph={query.data}
      refresh={async () => {
        const result = await query.refetch()
        return result.isError ? undefined : result.data
      }}
    />
  )
}
