import { useState } from 'react'
import { Button } from '../ui/button'
import { ModuleSettings } from './ModuleSettings'
import { Tasks } from './Tasks'
import {
  useModules,
  useObservations,
  useRunModule,
  type Observation,
} from './api'

export function PluginsPage() {
  const modules = useModules()
  return (
    <section className="record-panel">
      <h1>Модули</h1>
      <p className="muted">Встроенные модули исследования.</p>
      {modules.isPending ? (
        <p role="status">Загрузка…</p>
      ) : modules.isError ? (
        <p role="alert">{modules.error.message}</p>
      ) : (
        <div className="record-list">
          {modules.data.map((module) => (
            <ModuleSettings
              key={
                module.name + module.timeout_seconds + module.rate_limit_seconds
              }
              module={module}
            />
          ))}
        </div>
      )}
    </section>
  )
}
function ResultDetails({ observation }: { observation: Observation }) {
  return (
    <details className="observation">
      <summary>
        <strong>{observation.result.summary}</strong> · {observation.target} ·{' '}
        {new Date(observation.created_at).toLocaleString()}
      </summary>
      <pre>{JSON.stringify(observation.result.findings, null, 2)}</pre>
      {observation.result.sources.length > 0 && (
        <p>Источники · {observation.result.sources.join(', ')}</p>
      )}
      {observation.result.limitations.map((limit) => (
        <p className="muted" key={limit}>
          {limit}
        </p>
      ))}
    </details>
  )
}

export function IntelligencePanel({ caseId }: { caseId: string }) {
  const modules = useModules()
  const run = useRunModule(caseId)
  const [name, setName] = useState('domain')
  const [target, setTarget] = useState('')
  const [selector, setSelector] = useState('')
  const [urls, setUrls] = useState('')
  const [file, setFile] = useState<File>()
  const [offset, setOffset] = useState(0)
  const [search, setSearch] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const history = useObservations(caseId, offset, search)
  const selected = modules.data?.find((module) => module.name === name)
  return (
    <section className="record-panel">
      <h2>Исследовательские модули</h2>
      <p className="muted">
        Добавьте разрешённые цели отдельными строками в область дела.
        Проверяются только указанные цели.
      </p>
      {modules.isPending ? (
        <p role="status">Загрузка модулей…</p>
      ) : modules.isError ? (
        <p role="alert">{modules.error.message}</p>
      ) : (
        <form
          className="intelligence-form"
          onSubmit={(event) => {
            event.preventDefault()
            run.mutate(
              {
                name,
                target,
                selector,
                urls: urls
                  .split('\n')
                  .map((value) => value.trim())
                  .filter(Boolean),
                file,
              },
              { onSuccess: () => setOffset(0) },
            )
          }}
        >
          <label className="form-field">
            Модуль
            <select
              value={name}
              onChange={(event) => {
                setName(event.target.value)
                setFile(undefined)
                run.reset()
              }}
            >
              {modules.data.map((module) => (
                <option
                  key={module.name}
                  value={module.name}
                  disabled={!module.enabled}
                >
                  {module.title}
                  {module.enabled ? '' : ' (отключён)'}
                </option>
              ))}
            </select>
          </label>
          <p className="muted">{selected?.description}</p>
          {selected?.file ? (
            <label className="form-field">
              Файл до 10 МБ
              <input
                key={name}
                type="file"
                required
                onChange={(event) => setFile(event.target.files?.[0])}
              />
            </label>
          ) : (
            <>
              <label className="form-field">
                Цель
                <input
                  required
                  maxLength={2000}
                  value={target}
                  onChange={(event) => setTarget(event.target.value)}
                />
              </label>
              {name === 'email' && (
                <label className="form-field">
                  Селектор DKIM (необязательно)
                  <input
                    value={selector}
                    onChange={(event) => setSelector(event.target.value)}
                  />
                </label>
              )}
              {name === 'username' && (
                <label className="form-field">
                  Ссылки на публичные профили, до 5
                  <textarea
                    required
                    value={urls}
                    onChange={(event) => setUrls(event.target.value)}
                  />
                </label>
              )}
            </>
          )}
          <Button type="submit" disabled={run.isPending || !selected?.enabled}>
            {run.isPending ? 'Проверка…' : 'Запустить проверку'}
          </Button>
          {run.isError && (
            <p role="alert" className="error-text">
              {run.error.message}
            </p>
          )}
          {run.isSuccess && <p role="status">Задача добавлена в очередь.</p>}
        </form>
      )}
      <Tasks caseId={caseId} />
      <div className="section-heading">
        <h2>История проверок</h2>
      </div>
      <form
        className="actions"
        onSubmit={(event) => {
          event.preventDefault()
          setSearch(searchInput)
          setOffset(0)
        }}
      >
        <input
          className="search-input"
          aria-label="Поиск по результатам"
          value={searchInput}
          onChange={(event) => setSearchInput(event.target.value)}
        />
        <Button type="submit" variant="outline">
          Найти
        </Button>
      </form>
      {history.isPending ? (
        <p role="status">Загрузка…</p>
      ) : history.isError ? (
        <p role="alert">{history.error.message}</p>
      ) : history.data.length === 0 ? (
        <p className="muted">Проверок пока нет.</p>
      ) : (
        <div className="record-list">
          {history.data.map((item) => (
            <ResultDetails key={item.id} observation={item} />
          ))}
        </div>
      )}
      <div className="actions pagination">
        <Button
          variant="outline"
          disabled={!offset}
          onClick={() => setOffset(Math.max(0, offset - 50))}
        >
          Назад
        </Button>
        <Button
          variant="outline"
          disabled={!history.data || history.data.length < 50}
          onClick={() => setOffset(offset + 50)}
        >
          Далее
        </Button>
      </div>
    </section>
  )
}
