import { describe, expect, it } from 'vitest'
import type { Graph } from './api'
import {
  emptyFilters,
  initialPosition,
  restorePositions,
  visibleGraph,
} from './graphData'

const graph: Graph = {
  entities: [
    {
      id: 'a',
      type: 'domain',
      value: 'example.com',
      display_name: '',
      confidence: 90,
      verification: 'verified',
    },
    {
      id: 'b',
      type: 'ip',
      value: '8.8.8.8',
      display_name: '',
      confidence: 60,
      verification: 'possible',
    },
    {
      id: 'c',
      type: 'email',
      value: 'test@example.com',
      display_name: '',
      confidence: 20,
      verification: 'unverified',
    },
  ],
  relations: [
    {
      id: 'ab',
      source_id: 'a',
      target_id: 'b',
      type: 'resolves_to',
      directed: true,
    },
    {
      id: 'bc',
      source_id: 'b',
      target_id: 'c',
      type: 'references',
      directed: false,
    },
  ],
  revision: 0,
  state: null,
}

describe('фильтры графа', () => {
  it('сохраняют только связи между видимыми объектами', () => {
    const result = visibleGraph(graph, { ...emptyFilters, minConfidence: 50 })
    expect(result.entities.map((entity) => entity.id)).toEqual(['a', 'b'])
    expect(result.relations.map((relation) => relation.id)).toEqual(['ab'])
  })

  it('учитывают соседей в обоих направлениях и тип связи', () => {
    const result = visibleGraph(graph, {
      ...emptyFilters,
      neighborsOf: 'c',
      relationType: 'references',
    })
    expect(result.entities.map((entity) => entity.id)).toEqual(['b', 'c'])
    expect(result.relations.map((relation) => relation.id)).toEqual(['bc'])
  })

  it('ищут без учёта регистра и фильтруют типы', () => {
    expect(
      visibleGraph(graph, {
        ...emptyFilters,
        search: 'EXAMPLE',
        entityType: 'email',
      }).entities[0].id,
    ).toBe('c')
    expect(
      visibleGraph(graph, { ...emptyFilters, search: 'нет' }).entities,
    ).toEqual([])
  })
})

it('восстанавливает координаты только существующих объектов', () => {
  const result = restorePositions(
    {
      positions: { a: { x: 1, y: 2 }, deleted: { x: 3, y: 4 } },
      viewport: null,
    },
    graph,
  )
  expect(result.positions).toEqual({ a: { x: 1, y: 2 } })
  expect(initialPosition(0, 1)).toEqual({ x: 100, y: 0 })
})
