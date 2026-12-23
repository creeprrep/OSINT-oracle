import { useQuery } from '@tanstack/react-query'
import type { RecordData } from '../investigations/api'

export type Point = { x: number; y: number }
export type Viewport = { pan: Point; zoom: number }
export type LayoutState = {
  positions: Record<string, Point>
  viewport: Viewport | null
}
export type Entity = RecordData & {
  type: string
  value: string
  display_name: string
  confidence: number
  verification: string
}
export type Relation = RecordData & {
  source_id: string
  target_id: string
  type: string
  directed: boolean
}
export type Graph = {
  entities: Entity[]
  relations: Relation[]
  revision: number
  state: LayoutState | null
}
export type LayoutEntry = { revision: number; created_at: string }
export type LayoutVersion = { revision: number; state: LayoutState }
export type GraphEvent = {
  id: string
  kind: string
  resource_id: string
  created_at: string
  details: Record<string, unknown> | null
}

export async function graphRequest<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch('/api/v1/cases/' + path, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    signal: AbortSignal.timeout(15000),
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

export function useGraph(caseId: string) {
  return useQuery({
    queryKey: ['graph', caseId],
    queryFn: () => graphRequest<Graph>(caseId + '/graph'),
    refetchOnWindowFocus: false,
  })
}
