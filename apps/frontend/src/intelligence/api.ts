import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

export interface ModuleManifest {
  name: string
  title: string
  description: string
  enabled: boolean
  file: boolean
  permissions: string[]
  timeout_seconds: number
  rate_limit_seconds: number
}

export interface Observation {
  id: string
  module: string
  target: string
  created_at: string
  result: {
    summary: string
    findings: Record<string, unknown>
    sources: string[]
    limitations: string[]
  }
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1/' + path, {
    ...options,
    signal: AbortSignal.timeout(55000),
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
  return response.json() as Promise<T>
}

export function useModules() {
  return useQuery({
    queryKey: ['intelligence', 'modules'],
    queryFn: () => api<ModuleManifest[]>('intelligence/modules'),
  })
}

export function useToggleModule() {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: ({
      name,
      ...settings
    }: {
      name: string
      enabled?: boolean
      timeout_seconds?: number
      rate_limit_seconds?: number
    }) =>
      api<ModuleManifest>('intelligence/modules/' + name, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(settings),
      }),
    onSuccess: () =>
      cache.invalidateQueries({ queryKey: ['intelligence', 'modules'] }),
  })
}

export function useObservations(caseId: string, offset: number, search = '') {
  return useQuery({
    queryKey: ['intelligence', 'observations', caseId, offset, search],
    queryFn: () =>
      api<Observation[]>(
        'cases/' +
          caseId +
          '/observations?limit=50&offset=' +
          offset +
          '&q=' +
          encodeURIComponent(search),
      ),
  })
}

export function useRunModule(caseId: string) {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: ({
      name,
      target,
      selector,
      urls,
      file,
    }: {
      name: string
      target: string
      selector: string
      urls: string[]
      file?: File
    }): Promise<Observation | Task> =>
      file
        ? api<Task>(
            'cases/' +
              caseId +
              '/tasks/file/' +
              name +
              '?filename=' +
              encodeURIComponent(file.name),
            {
              method: 'POST',
              body: file,
              headers: { 'Content-Type': 'application/octet-stream' },
            },
          )
        : api<Task>('cases/' + caseId + '/tasks', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              module: name,
              input: { target, selector, urls },
            }),
          }),
    onSuccess: async () => {
      await cache.invalidateQueries({
        queryKey: ['intelligence', 'observations', caseId],
      })
      await cache.invalidateQueries({ queryKey: ['records'] })
      await cache.invalidateQueries({ queryKey: ['tasks', caseId] })
    },
  })
}

export interface Task {
  id: string
  module: string
  status: string
  attempts: number
  progress: number
  error: string
  created_at: string
}
