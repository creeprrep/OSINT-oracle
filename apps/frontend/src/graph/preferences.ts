import { entityTypes, relationTypes } from '../investigations/fields'
import type { GraphLayout } from './GraphCanvas'

export type GraphPreferences = {
  entityType: string
  relationType: string
  minConfidence: number
  layout: GraphLayout
  panelWidth: number
}

const defaults: GraphPreferences = {
  entityType: '',
  relationType: '',
  minConfidence: 0,
  layout: 'cose',
  panelWidth: 260,
}
const layouts: GraphLayout[] = ['cose', 'circle', 'grid', 'breadthfirst']

export function readPreferences(caseId: string): GraphPreferences {
  try {
    const raw = localStorage.getItem('oracle.graph.' + caseId)
    if (!raw) return defaults
    const value: unknown = JSON.parse(raw)
    if (!value || typeof value !== 'object') return defaults
    const stored = value as Partial<GraphPreferences>
    return {
      entityType:
        stored.entityType && entityTypes.includes(stored.entityType)
          ? stored.entityType
          : '',
      relationType:
        stored.relationType && relationTypes.includes(stored.relationType)
          ? stored.relationType
          : '',
      minConfidence:
        typeof stored.minConfidence === 'number' &&
        Number.isFinite(stored.minConfidence)
          ? Math.min(100, Math.max(0, stored.minConfidence))
          : 0,
      layout:
        stored.layout && layouts.includes(stored.layout)
          ? stored.layout
          : 'cose',
      panelWidth:
        typeof stored.panelWidth === 'number' &&
        Number.isFinite(stored.panelWidth)
          ? Math.min(420, Math.max(220, stored.panelWidth))
          : 260,
    }
  } catch {
    return defaults
  }
}

export function writePreferences(
  caseId: string,
  preferences: GraphPreferences,
) {
  try {
    localStorage.setItem('oracle.graph.' + caseId, JSON.stringify(preferences))
  } catch {
    // В режиме без локального хранилища настройки действуют до закрытия страницы.
    return
  }
}
