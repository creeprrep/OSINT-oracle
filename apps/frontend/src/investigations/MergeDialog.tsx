import { useEffect, useRef, useState } from 'react'
import {
  useMergeEntity,
  useEntityOptions,
  useDuplicates,
  type RecordData,
} from './api'
import { Button } from '../ui/button'

export function MergeDialog({
  caseId,
  record,
  onClose,
}: {
  caseId: string
  record: RecordData
  onClose: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [target, setTarget] = useState('')
  const [error, setError] = useState('')
  const options = useEntityOptions(caseId, true)
  const duplicates = useDuplicates(caseId, record.id)
  const merge = useMergeEntity(caseId)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  return (
    <dialog
      ref={dialog}
      className="editor-dialog"
      onClose={onClose}
      onCancel={(event) => {
        if (merge.isPending) event.preventDefault()
      }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (
            !target ||
            !window.confirm(
              'Перенести связи в выбранный объект? Исходные данные сохранятся в заметке.',
            )
          )
            return
          merge.mutate(
            { source: record.id, target },
            {
              onSuccess: onClose,
              onError: (failure) => setError(failure.message),
            },
          )
        }}
      >
        <h2>Объединение объектов</h2>
        <p className="muted">
          Исходный объект будет удалён после переноса связей. Связи с самим
          собой будут удалены.
        </p>
        <label className="form-field">
          Оставить объект
          <select
            required
            value={target}
            onChange={(event) => setTarget(event.target.value)}
          >
            <option value="">Выберите объект</option>
            {(options.data ?? [])
              .filter((item) => item.id !== record.id)
              .map((item) => (
                <option key={item.id} value={item.id}>
                  {String(item.display_name || item.value)}
                </option>
              ))}
          </select>
        </label>
        {duplicates.isSuccess && duplicates.data.length > 0 && (
          <p className="muted">
            Возможные дубликаты:{' '}
            {duplicates.data
              .map((item) => String(item.display_name || item.value))
              .join(', ')}
          </p>
        )}
        {(options.isError || duplicates.isError || error) && (
          <p role="alert" className="error-text">
            {error || 'Не удалось загрузить объекты.'}
          </p>
        )}
        <div className="actions">
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={merge.isPending}
          >
            Отмена
          </Button>
          <Button type="submit" disabled={!target || merge.isPending}>
            Объединить
          </Button>
        </div>
      </form>
    </dialog>
  )
}
