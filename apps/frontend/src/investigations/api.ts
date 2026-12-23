import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

export type Resource = 'cases' | 'entities' | 'relations' | 'notes' | 'events'
export type EditableResource = Exclude<Resource, 'events'>
export type RecordData = { id: string } & Record<string, unknown>

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1/' + path, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    signal: AbortSignal.timeout(10000),
  })
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const message =
      body &&
      typeof body === 'object' &&
      'error' in body &&
      body.error &&
      typeof body.error === 'object' &&
      'message' in body.error &&
      typeof body.error.message === 'string'
        ? body.error.message
        : 'Не удалось выполнить запрос'
    throw new Error(message)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

function pathFor(resource: Resource, caseId?: string) {
  return resource === 'cases' ? 'cases' : 'cases/' + caseId + '/' + resource
}

export function useRecords(
  resource: Resource,
  caseId?: string,
  offset = 0,
  enabled = true,
  search = '',
  entityType = '',
) {
  return useQuery({
    queryKey: ['records', resource, caseId, offset, search, entityType],
    queryFn: () =>
      request<RecordData[]>(
        pathFor(resource, caseId) +
          '?limit=100&offset=' +
          offset +
          (resource === 'entities'
            ? '&q=' +
              encodeURIComponent(search) +
              '&entity_type=' +
              encodeURIComponent(entityType)
            : ''),
      ),
    enabled: enabled && (resource === 'cases' || Boolean(caseId)),
  })
}

export function useRecord(resource: 'cases', id?: string) {
  return useQuery({
    queryKey: ['record', resource, id],
    queryFn: () => request<RecordData>('cases/' + id),
    enabled: Boolean(id),
  })
}

export function useSaveRecord(resource: EditableResource, caseId?: string) {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      values,
    }: {
      id?: string
      values: Record<string, unknown>
    }) =>
      request<RecordData>(pathFor(resource, caseId) + (id ? '/' + id : ''), {
        method: id ? 'PUT' : 'POST',
        body: JSON.stringify(values),
      }),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ['records'] })
      await cache.invalidateQueries({ queryKey: ['record'] })
    },
  })
}

export function useDeleteRecord(resource: EditableResource, caseId?: string) {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      request<void>(pathFor(resource, caseId) + '/' + id, { method: 'DELETE' }),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ['records'] })
      await cache.invalidateQueries({ queryKey: ['record'] })
    },
  })
}

export function useEntityOptions(caseId?: string, enabled = false) {
  return useQuery({
    queryKey: ['records', 'entity-options', caseId],
    queryFn: async () => {
      const result: RecordData[] = []
      for (let offset = 0; offset < 100000; offset += 200) {
        const page = await request<RecordData[]>(
          'cases/' + caseId + '/entities?limit=200&offset=' + offset,
        )
        result.push(...page)
        if (page.length < 200) return result
      }
      throw new Error('Слишком много объектов для выбора')
    },
    enabled: enabled && Boolean(caseId),
  })
}

export function useDuplicates(caseId: string, id: string) {
  return useQuery({
    queryKey: ['records', 'duplicates', caseId, id],
    queryFn: () =>
      request<RecordData[]>(
        'cases/' + caseId + '/entities/' + id + '/duplicates',
      ),
  })
}

export function useMergeEntity(caseId: string) {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: ({ source, target }: { source: string; target: string }) =>
      request<RecordData>(
        'cases/' + caseId + '/entities/' + source + '/merge',
        {
          method: 'POST',
          body: JSON.stringify({ target_id: target }),
        },
      ),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ['records'] })
    },
  })
}
