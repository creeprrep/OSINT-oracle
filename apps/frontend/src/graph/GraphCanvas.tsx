import cytoscape, {
  type Core,
  type ElementDefinition,
  type StylesheetJson,
} from 'cytoscape'
import {
  useEffect,
  useImperativeHandle,
  useRef,
  type Ref,
  type PointerEvent,
  type ReactNode,
} from 'react'
import type { Graph, LayoutState, Point } from './api'
import { label } from '../investigations/fields'
import {
  entityLabel,
  initialPosition,
  visibleGraph,
  type Filters,
} from './graphData'

export type GraphLayout = 'cose' | 'circle' | 'grid' | 'breadthfirst'
export type GraphContext = {
  id: string
  kind: 'entity' | 'relation'
  x: number
  y: number
}
export type CanvasHandle = {
  snapshot: () => LayoutState
  restore: (state: LayoutState) => void
  layout: (layout: GraphLayout) => void
  fit: () => void
  zoom: (factor: number) => void
  select: (id: string, additive?: boolean) => void
  center: (id: string) => void
  clear: () => void
  png: () => Blob
}

const style: StylesheetJson = [
  {
    selector: 'node',
    style: {
      'background-color': '#32264f',
      'border-color': '#a78bfa',
      'border-width': 2,
      width: 44,
      height: 44,
      label: 'data(label)',
      color: '#e2e8f0',
      'font-size': 11,
      'text-valign': 'bottom',
      'text-margin-y': 8,
      'text-wrap': 'ellipsis',
      'text-max-width': '135px',
      'text-background-color': '#10151f',
      'text-background-opacity': 0.9,
      'text-background-padding': '3px',
    },
  },
  {
    selector:
      'node[entityType = "domain"], node[entityType = "subdomain"], node[entityType = "url"]',
    style: {
      shape: 'round-rectangle',
      'border-color': '#67c4d4',
      'background-color': '#173842',
    },
  },
  {
    selector: 'node[entityType = "ip"], node[entityType = "asn"]',
    style: {
      shape: 'diamond',
      'border-color': '#e5b975',
      'background-color': '#403323',
    },
  },
  {
    selector: 'edge',
    style: {
      width: 1.5,
      'line-color': '#64748b',
      'target-arrow-color': '#94a3b8',
      'curve-style': 'bezier',
      label: 'data(label)',
      'font-size': 9,
      color: '#a8b6c9',
      'text-background-color': '#10151f',
      'text-background-opacity': 0.9,
      'text-background-padding': '2px',
      'text-rotation': 'autorotate',
    },
  },
  { selector: 'edge[?directed]', style: { 'target-arrow-shape': 'triangle' } },
  {
    selector: ':selected',
    style: {
      'border-color': '#f8fafc',
      'border-width': 4,
      'line-color': '#c4b5fd',
      'target-arrow-color': '#c4b5fd',
    },
  },
  { selector: '.filtered', style: { display: 'none' } },
]

function snapshot(cy: Core): LayoutState {
  const positions: Record<string, Point> = {}
  cy.nodes().forEach((node) => {
    positions[node.id()] = { ...node.position() }
  })
  return { positions, viewport: { pan: { ...cy.pan() }, zoom: cy.zoom() } }
}

function fitVisible(cy: Core) {
  const elements = cy.elements(':visible')
  if (!elements.length) return
  cy.fit(elements, 45)
  // Для небольшого графа автоматическое вписывание иначе чрезмерно увеличивает узлы.
  if (cy.zoom() > 1.5) {
    cy.zoom({
      level: 1.5,
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
    })
  }
}

function elements(
  graph: Graph,
  state: LayoutState | null,
): ElementDefinition[] {
  return [
    ...graph.entities.map((entity, index) => ({
      data: {
        id: entity.id,
        label: entityLabel(entity),
        entityType: entity.type,
      },
      position:
        state?.positions[entity.id] ??
        initialPosition(index, graph.entities.length),
    })),
    ...graph.relations.map((relation) => ({
      data: {
        id: relation.id,
        source: relation.source_id,
        target: relation.target_id,
        directed: relation.directed,
        label: label(relation.type),
      },
    })),
  ]
}

type Memory = { state: LayoutState; selected: string[] }
type MapTransform = { scale: number; x: number; y: number }

export function GraphCanvas({
  graph,
  filters,
  onSelection,
  onContext,
  onChange,
  ref,
  children,
}: {
  graph: Graph
  filters: Filters
  onSelection: (ids: string[], focused: string | null) => void
  onContext: (context: GraphContext) => void
  onChange: () => void
  ref: Ref<CanvasHandle>
  children?: ReactNode
}) {
  const container = useRef<HTMLDivElement>(null)
  const minimap = useRef<HTMLCanvasElement>(null)
  const core = useRef<Core | null>(null)
  const memory = useRef<Memory | null>(null)
  const transform = useRef<MapTransform | null>(null)

  useImperativeHandle(
    ref,
    () => ({
      snapshot: () =>
        core.current
          ? snapshot(core.current)
          : { positions: {}, viewport: null },
      restore: (state) => {
        const cy = core.current
        if (!cy) return
        cy.batch(() =>
          cy.nodes().forEach((node) => {
            const point = state.positions[node.id()]
            if (point) node.position(point)
          }),
        )
        if (state.viewport) cy.viewport(state.viewport)
        else fitVisible(cy)
        onChange()
      },
      layout: (name) => {
        const cy = core.current
        if (!cy || !cy.nodes(':visible').length) return
        cy.elements(':visible')
          .layout({
            name,
            animate: false,
            fit: false,
            padding: 45,
          })
          .run()
        fitVisible(cy)
        onChange()
      },
      fit: () => {
        if (core.current) fitVisible(core.current)
      },
      zoom: (factor) => {
        const cy = core.current
        if (!cy) return
        cy.zoom({
          level: Math.max(0.1, Math.min(4, cy.zoom() * factor)),
          renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
        })
      },
      select: (id, additive = false) => {
        const cy = core.current
        if (!cy) return
        if (!additive) cy.elements().unselect()
        cy.getElementById(id).select()
      },
      center: (id) => {
        const cy = core.current
        const element = cy?.getElementById(id)
        if (cy && element?.length) cy.center(element)
      },
      clear: () => core.current?.elements().unselect(),
      png: () => {
        if (!core.current) throw new Error('Граф недоступен')
        return core.current.png({
          output: 'blob',
          full: true,
          bg: '#10151f',
          scale: 2,
        })
      },
    }),
    [onChange],
  )

  useEffect(() => {
    if (!container.current) return
    const previous = memory.current
    const state = previous?.state ?? graph.state
    const cy = cytoscape({
      container: container.current,
      elements: elements(graph, state),
      style,
      layout: { name: 'preset', fit: false },
      minZoom: 0.1,
      maxZoom: 4,
      selectionType: 'additive',
      boxSelectionEnabled: true,
    })
    core.current = cy
    if (!state) {
      cy.layout({
        name: graph.entities.length > 300 ? 'grid' : 'cose',
        animate: false,
        fit: false,
        padding: 45,
      }).run()
      fitVisible(cy)
    } else if (previous && !Object.keys(previous.state.positions).length)
      fitVisible(cy)
    else if (state.viewport) cy.viewport(state.viewport)
    else fitVisible(cy)
    if (previous)
      previous.selected.forEach((id) => cy.getElementById(id).select())

    let frame = 0
    const draw = () => {
      frame = 0
      const canvas = minimap.current
      const context = canvas?.getContext('2d')
      if (!canvas || !context) return
      const width = canvas.width
      const height = canvas.height
      context.clearRect(0, 0, width, height)
      const nodes = cy.nodes(':visible')
      if (!nodes.length) {
        transform.current = null
        return
      }
      const bounds = nodes.boundingBox({
        includeLabels: false,
        includeOverlays: false,
      })
      const scale = Math.min(
        (width - 16) / Math.max(bounds.w, 1),
        (height - 16) / Math.max(bounds.h, 1),
      )
      const x = (width - bounds.w * scale) / 2 - bounds.x1 * scale
      const y = (height - bounds.h * scale) / 2 - bounds.y1 * scale
      transform.current = { scale, x, y }
      context.strokeStyle = '#64748b'
      context.lineWidth = 1
      cy.edges(':visible').forEach((edge) => {
        const a = edge.source().position()
        const b = edge.target().position()
        context.beginPath()
        context.moveTo(a.x * scale + x, a.y * scale + y)
        context.lineTo(b.x * scale + x, b.y * scale + y)
        context.stroke()
      })
      context.fillStyle = '#b79aff'
      nodes.forEach((node) => {
        const point = node.position()
        context.beginPath()
        context.arc(point.x * scale + x, point.y * scale + y, 2, 0, Math.PI * 2)
        context.fill()
      })
      const extent = cy.extent()
      context.strokeStyle = '#e2e8f0'
      context.lineWidth = 1.5
      context.strokeRect(
        extent.x1 * scale + x,
        extent.y1 * scale + y,
        extent.w * scale,
        extent.h * scale,
      )
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(draw)
    }
    const selection = (focused: string | null = null) => {
      const ids = cy.elements(':selected').map((element) => element.id())
      onSelection(ids, focused ?? ids.at(-1) ?? null)
    }
    cy.on('select unselect', (event) =>
      selection(event.target.selected() ? event.target.id() : null),
    )
    cy.on('cxttap', 'node, edge', (event) => {
      const target = event.target
      if (!target.selected()) {
        cy.elements().unselect()
        target.select()
      }
      onContext({
        id: target.id(),
        kind: target.isNode() ? 'entity' : 'relation',
        x: event.renderedPosition.x,
        y: event.renderedPosition.y,
      })
    })
    cy.on('tap', (event) => {
      if (event.target === cy) onContext({ id: '', kind: 'entity', x: 0, y: 0 })
    })
    cy.on('dragfree', 'node', onChange)
    cy.on('pan zoom', onChange)
    cy.on('render', schedule)
    const observer = new ResizeObserver(() => {
      cy.resize()
      schedule()
    })
    observer.observe(container.current)
    selection()
    schedule()
    return () => {
      memory.current = {
        state: snapshot(cy),
        selected: cy.elements(':selected').map((element) => element.id()),
      }
      observer.disconnect()
      if (frame) cancelAnimationFrame(frame)
      cy.destroy()
      core.current = null
    }
  }, [graph, onSelection, onContext, onChange])

  useEffect(() => {
    const cy = core.current
    if (!cy) return
    const visible = visibleGraph(graph, filters)
    const ids = new Set(
      [...visible.entities, ...visible.relations].map((record) => record.id),
    )
    cy.batch(() =>
      cy.elements().forEach((element) => {
        const hidden = !ids.has(element.id())
        element.toggleClass('filtered', hidden)
        if (hidden) element.unselect()
      }),
    )
  }, [graph, filters, onSelection, onContext, onChange])

  function navigate(event: PointerEvent<HTMLCanvasElement>) {
    const cy = core.current
    const mapping = transform.current
    if (!cy || !mapping) return
    const rect = event.currentTarget.getBoundingClientRect()
    const px =
      ((event.clientX - rect.left) * event.currentTarget.width) / rect.width
    const py =
      ((event.clientY - rect.top) * event.currentTarget.height) / rect.height
    const point = {
      x: (px - mapping.x) / mapping.scale,
      y: (py - mapping.y) / mapping.scale,
    }
    cy.pan({
      x: cy.width() / 2 - point.x * cy.zoom(),
      y: cy.height() / 2 - point.y * cy.zoom(),
    })
  }

  return (
    <div className="graph-stage">
      <div
        ref={container}
        className="graph-canvas"
        role="img"
        aria-label="Интерактивный граф. Для выбора с клавиатуры используйте список объектов."
      />
      <canvas
        ref={minimap}
        className="graph-minimap"
        width={180}
        height={112}
        aria-label="Мини-карта графа"
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId)
          navigate(event)
        }}
        onPointerMove={(event) => {
          if (event.buttons === 1) navigate(event)
        }}
      />
      {children}
    </div>
  )
}
