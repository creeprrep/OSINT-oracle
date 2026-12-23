import { Button } from '../ui/button'
import { type ModuleManifest, useToggleModule } from './api'

export function ModuleSettings({ module }: { module: ModuleManifest }) {
  const update = useToggleModule()
  return (
    <article className="record-row">
      <div className="record-info">
        <strong>{module.title}</strong>
        <p>{module.description}</p>
        <p>Разрешения · {module.permissions.join(', ')}</p>
      </div>
      <form
        className="module-settings"
        onSubmit={(event) => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          update.mutate({
            name: module.name,
            timeout_seconds: Number(form.get('timeout')),
            rate_limit_seconds: Number(form.get('rate')),
          })
        }}
      >
        <label>
          Таймаут, с{' '}
          <input
            name="timeout"
            type="number"
            min={5}
            max={45}
            required
            defaultValue={module.timeout_seconds}
          />
        </label>
        <label>
          Интервал, с{' '}
          <input
            name="rate"
            type="number"
            min={1}
            max={60}
            required
            defaultValue={module.rate_limit_seconds}
          />
        </label>
        <Button variant="outline" disabled={update.isPending}>
          Сохранить
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={update.isPending}
          onClick={() =>
            update.mutate({ name: module.name, enabled: !module.enabled })
          }
        >
          {module.enabled ? 'Отключить' : 'Включить'}
        </Button>
      </form>
      {update.isError && (
        <p className="error-text" role="alert">
          {update.error.message}
        </p>
      )}
    </article>
  )
}
