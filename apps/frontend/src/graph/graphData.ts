import type { Entity, Graph, LayoutState, Point } from './api'

export type Filters = {
  search: string
  entityType: string
  relationType: string
  minConfidence: number
  neighborsOf: string | null
}

export const emptyFilters: Filters = {
  search: '',
  entityType: '',
  relationType: '',
  minConfidence: 0,
  neighborsOf: null,
}

export function entityLabel(entity: Entity) {
  return entity.display_name || entity.value
}

export function initialPosition(index: number, count: number): Point {
  const angle = (index / Math.max(count, 1)) * 2 * Math.PI
  const radius = Math.max(100, Math.sqrt(count) * 32)
  return { x: radius * Math.cos(angle), y: radius * Math.sin(angle) }
}

export function visibleGraph(graph: Graph, filters: Filters) {
  const neighbors = new Set<string>()
  if (filters.neighborsOf) {
    neighbors.add(filters.neighborsOf)
    for (const relation of graph.relations) {
      if (relation.source_id === filters.neighborsOf)
        neighbors.add(relation.target_id)
      if (relation.target_id === filters.neighborsOf)
        neighbors.add(relation.source_id)
    }
  }
  const search = filters.search.trim().toLocaleLowerCase()
  const entities = graph.entities.filter(
    (entity) =>
      (!filters.entityType || entity.type === filters.entityType) &&
      (!search ||
        [entityLabel(entity), entity.value, entity.type].some((value) =>
          value.toLocaleLowerCase().includes(search),
        )) &&
      entity.confidence >= filters.minConfidence &&
      (!filters.neighborsOf || neighbors.has(entity.id)),
  )
  const ids = new Set(entities.map((entity) => entity.id))
  const relations = graph.relations.filter(
    (relation) =>
      ids.has(relation.source_id) &&
      ids.has(relation.target_id) &&
      (!filters.relationType || relation.type === filters.relationType),
  )
  return { entities, relations }
}

export function restorePositions(
  state: LayoutState,
  graph: Graph,
): LayoutState {
  const ids = new Set(graph.entities.map((entity) => entity.id))
  return {
    positions: Object.fromEntries(
      Object.entries(state.positions).filter(([id]) => ids.has(id)),
    ),
    viewport: state.viewport,
  }
}
