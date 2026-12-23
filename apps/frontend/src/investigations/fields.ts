import type { EditableResource, RecordData } from './api'

export type Field = {
  name: string
  label: string
  kind?:
    | 'text'
    | 'area'
    | 'select'
    | 'number'
    | 'tags'
    | 'json'
    | 'boolean'
    | 'entity'
  options?: string[]
  required?: boolean
  initial?: string
}

export const entityTypes = [
  'username',
  'email',
  'domain',
  'subdomain',
  'ip',
  'asn',
  'url',
  'public_profile',
  'organization',
  'github_repository',
  'certificate',
  'dns_record',
  'document',
  'image',
  'file_hash',
  'cve',
  'technology',
  'evidence',
  'custom',
]
export const relationTypes = [
  'resolves_to',
  'hosted_on',
  'references',
  'contains',
  'associated_with',
  'published_by',
  'observed_in',
  'possible_match',
  'verified_match',
  'custom',
]
const verification = ['unverified', 'possible', 'verified', 'rejected']

export const labels: Record<string, string> = {
  username: 'Имя пользователя',
  email: 'Email',
  domain: 'Домен',
  subdomain: 'Поддомен',
  ip: 'IP-адрес',
  asn: 'ASN',
  url: 'URL',
  public_profile: 'Публичный профиль',
  organization: 'Организация',
  github_repository: 'Репозиторий GitHub',
  certificate: 'Сертификат',
  dns_record: 'DNS-запись',
  document: 'Документ',
  image: 'Изображение',
  file_hash: 'Хеш файла',
  cve: 'CVE',
  technology: 'Технология',
  evidence: 'Доказательство',
  custom: 'Другой',
  resolves_to: 'Разрешается в',
  hosted_on: 'Размещён на',
  references: 'Ссылается на',
  contains: 'Содержит',
  associated_with: 'Связан с',
  published_by: 'Опубликован',
  observed_in: 'Наблюдается в',
  possible_match: 'Возможное совпадение',
  verified_match: 'Подтверждённое совпадение',
  draft: 'Черновик',
  active: 'Активно',
  in_progress: 'В работе',
  under_review: 'На проверке',
  completed: 'Завершено',
  archived: 'Архив',
  low: 'Низкий',
  normal: 'Обычный',
  high: 'Высокий',
  critical: 'Критический',
  unverified: 'Не проверено',
  possible: 'Возможно',
  verified: 'Подтверждено',
  rejected: 'Отклонено',
}
export function label(value: string) {
  return labels[value] ?? value.replaceAll('_', ' ')
}

export const fields: Record<EditableResource, Field[]> = {
  cases: [
    { name: 'title', label: 'Название', required: true },
    { name: 'description', label: 'Описание', kind: 'area' },
    { name: 'goal', label: 'Цель', kind: 'area' },
    {
      name: 'scope',
      label: 'Разрешённая область (цели по одной на строку)',
      kind: 'area',
    },
    {
      name: 'priority',
      label: 'Приоритет',
      kind: 'select',
      options: ['low', 'normal', 'high', 'critical'],
      initial: 'normal',
    },
    {
      name: 'status',
      label: 'Статус',
      kind: 'select',
      options: [
        'draft',
        'active',
        'in_progress',
        'under_review',
        'completed',
        'archived',
      ],
      initial: 'draft',
    },
    { name: 'tags', label: 'Теги через запятую', kind: 'tags' },
  ],
  entities: [
    { name: 'type', label: 'Тип', kind: 'select', options: entityTypes },
    { name: 'value', label: 'Значение', required: true },
    { name: 'display_name', label: 'Отображаемое имя' },
    { name: 'description', label: 'Описание', kind: 'area' },
    { name: 'source', label: 'Источник' },
    {
      name: 'confidence',
      label: 'Достоверность, %',
      kind: 'number',
      initial: '0',
    },
    {
      name: 'verification',
      label: 'Проверка',
      kind: 'select',
      options: verification,
    },
    { name: 'tags', label: 'Теги через запятую', kind: 'tags' },
    {
      name: 'details',
      label: 'Метаданные (JSON)',
      kind: 'json',
      initial: '{}',
    },
  ],
  relations: [
    {
      name: 'source_id',
      label: 'Исходный объект',
      kind: 'entity',
      required: true,
    },
    {
      name: 'target_id',
      label: 'Конечный объект',
      kind: 'entity',
      required: true,
    },
    {
      name: 'type',
      label: 'Тип связи',
      kind: 'select',
      options: relationTypes,
    },
    {
      name: 'directed',
      label: 'Направленная',
      kind: 'boolean',
      initial: 'true',
    },
    { name: 'source', label: 'Источник', required: true },
    {
      name: 'explanation',
      label: 'Основание связи',
      kind: 'area',
      required: true,
    },
    {
      name: 'confidence',
      label: 'Достоверность, %',
      kind: 'number',
      initial: '0',
    },
    {
      name: 'verification',
      label: 'Проверка',
      kind: 'select',
      options: verification,
    },
  ],
  notes: [
    { name: 'title', label: 'Заголовок', required: true },
    { name: 'body', label: 'Текст', kind: 'area', required: true },
  ],
}

export function initialValue(field: Field, record?: RecordData): string {
  const value = record?.[field.name]
  if (value !== undefined && value !== null) {
    if (field.kind === 'json') return JSON.stringify(value, null, 2)
    if (Array.isArray(value)) return value.join(', ')
    return String(value)
  }
  return (
    field.initial ?? (field.kind === 'select' ? (field.options?.[0] ?? '') : '')
  )
}

export function parseFields(
  resource: EditableResource,
  form: FormData,
): Record<string, unknown> {
  const values: Record<string, unknown> = {}
  for (const field of fields[resource]) {
    const raw = String(form.get(field.name) ?? '').trim()
    if (field.kind === 'tags')
      values[field.name] = raw
        .split(',')
        .map((v) => v.trim())
        .filter(Boolean)
    else if (field.kind === 'number') values[field.name] = Number(raw)
    else if (field.kind === 'boolean') values[field.name] = form.has(field.name)
    else if (field.kind === 'json') {
      try {
        values[field.name] = JSON.parse(raw) as unknown
      } catch {
        throw new Error('Метаданные должны содержать корректный JSON')
      }
    } else values[field.name] = raw
  }
  return values
}
