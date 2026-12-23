import { useEffect, useRef, useState } from 'react'
import { Button } from '../ui/button'
import {
  type EditableResource,
  type RecordData,
  useEntityOptions,
  useSaveRecord,
} from './api'
import { fields, initialValue, label, parseFields, type Field } from './fields'

interface Props {
  resource: EditableResource
  caseId?: string
  record?: RecordData
  initial?: RecordData
  onClose: () => void
}

export function RecordEditor({
  resource,
  caseId,
  record,
  initial,
  onClose,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  const save = useSaveRecord(resource, caseId)
  const entities = useEntityOptions(caseId, resource === 'relations')
  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  function control(field: Field) {
    const value = initialValue(field, record ?? initial)
    const common = {
      id: 'field-' + field.name,
      name: field.name,
      required: field.required,
    }
    if (field.kind === 'area' || field.kind === 'json') {
      return (
        <textarea
          {...common}
          rows={field.kind === 'json' ? 4 : 3}
          defaultValue={value}
          maxLength={10000}
        />
      )
    }
    if (field.kind === 'select' || field.kind === 'entity') {
      if (field.kind === 'entity' && !entities.isSuccess) {
        return (
          <select {...common} key="loading" disabled>
            <option>
              {entities.isError
                ? 'Не удалось загрузить объекты'
                : 'Загрузка объектов…'}
            </option>
          </select>
        )
      }
      const options =
        field.kind === 'entity'
          ? (entities.data ?? []).map((entity) => ({
              value: entity.id,
              text: String(entity.display_name || entity.value),
            }))
          : (field.options ?? []).map((option) => ({
              value: option,
              text: label(option),
            }))
      return (
        <select {...common} key="ready" defaultValue={value}>
          {field.kind === 'entity' && <option value="">Выберите объект</option>}
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.text}
            </option>
          ))}
        </select>
      )
    }
    if (field.kind === 'boolean')
      return (
        <input {...common} type="checkbox" defaultChecked={value === 'true'} />
      )
    return (
      <input
        {...common}
        type={field.kind === 'number' ? 'number' : 'text'}
        min={field.kind === 'number' ? 0 : undefined}
        max={field.kind === 'number' ? 100 : undefined}
        step={field.kind === 'number' ? 'any' : undefined}
        maxLength={10000}
        defaultValue={value}
      />
    )
  }

  return (
    <dialog
      ref={dialog}
      className="editor-dialog"
      onClose={onClose}
      onCancel={(event) => {
        if (save.isPending) event.preventDefault()
      }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault()
          setError('')
          try {
            const values = parseFields(
              resource,
              new FormData(event.currentTarget),
            )
            save.mutate(
              { id: record?.id, values },
              {
                onSuccess: onClose,
                onError: (failure) => setError(failure.message),
              },
            )
          } catch (failure) {
            setError(
              failure instanceof Error
                ? failure.message
                : 'Проверьте поля формы',
            )
          }
        }}
      >
        <h2>{record ? 'Редактирование' : 'Добавление'}</h2>
        {resource === 'relations' && entities.isError && (
          <p role="alert">Не удалось загрузить объекты.</p>
        )}
        <div className="editor-fields">
          {fields[resource].map((field) => (
            <div className="form-field" key={field.name}>
              <label htmlFor={'field-' + field.name}>{field.label}</label>
              {control(field)}
            </div>
          ))}
        </div>
        {error && (
          <p className="error-text" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={save.isPending}
          >
            Отмена
          </Button>
          <Button
            type="submit"
            disabled={
              save.isPending ||
              (resource === 'relations' && !entities.isSuccess)
            }
          >
            {save.isPending ? 'Сохранение…' : 'Сохранить'}
          </Button>
        </div>
      </form>
    </dialog>
  )
}
