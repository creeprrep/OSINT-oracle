from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from oracle_app.investigations import Offset, PageSize, Session, audit, require_case
from oracle_app.models import Entity, Event, GraphRevision, Relation
from oracle_app.schemas import EntityOutput, EventOutput, RelationOutput

router = APIRouter(prefix="/api/v1/cases/{case_id}/graph", tags=["Граф"])
Coordinate = Annotated[float, Field(ge=-10_000_000, le=10_000_000, allow_inf_nan=False)]


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: Coordinate
    y: Coordinate


class Viewport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pan: Point
    zoom: Annotated[float, Field(ge=0.1, le=4, allow_inf_nan=False)]


class LayoutState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    positions: Annotated[dict[UUID, Point], Field(max_length=2000)]
    viewport: Viewport | None = None


class LayoutInput(LayoutState):
    expected_revision: Annotated[int, Field(ge=0)]


class GraphOutput(BaseModel):
    entities: list[EntityOutput]
    relations: list[RelationOutput]
    revision: int
    state: LayoutState | None


async def latest_revision(session: Session, case_id: UUID) -> GraphRevision | None:
    return await session.scalar(
        select(GraphRevision)
        .where(GraphRevision.case_id == str(case_id))
        .order_by(GraphRevision.revision.desc())
        .limit(1)
    )


@router.get("", response_model=GraphOutput)
async def get_graph(case_id: UUID, session: Session):
    await require_case(session, case_id)
    entities = (
        await session.scalars(
            select(Entity).where(Entity.case_id == str(case_id)).order_by(Entity.id).limit(2001)
        )
    ).all()
    relations = (
        await session.scalars(
            select(Relation)
            .where(Relation.case_id == str(case_id))
            .order_by(Relation.id)
            .limit(5001)
        )
    ).all()
    if len(entities) > 2000 or len(relations) > 5000:
        raise HTTPException(422, "Граф превышает лимит 2000 объектов или 5000 связей")
    revision = await latest_revision(session, case_id)
    return {
        "entities": entities,
        "relations": relations,
        "revision": revision.revision if revision else 0,
        "state": revision.state if revision else None,
    }


@router.post("/layouts", status_code=201)
async def save_layout(case_id: UUID, payload: LayoutInput, session: Session):
    await require_case(session, case_id)
    latest = await latest_revision(session, case_id)
    current = latest.revision if latest else 0
    if current != payload.expected_revision:
        raise HTTPException(409, "Раскладка изменена. Обновите граф перед сохранением")
    if payload.positions:
        ids = set(
            (await session.scalars(select(Entity.id).where(Entity.case_id == str(case_id)))).all()
        )
        if any(str(entity_id) not in ids for entity_id in payload.positions):
            raise HTTPException(
                422, "Раскладка содержит объекты другого дела или удалённые объекты"
            )
    state = payload.model_dump(mode="json", exclude={"expected_revision"})
    revision = GraphRevision(case_id=str(case_id), revision=current + 1, state=state)
    session.add(revision)
    try:
        await session.flush()
        audit(session, str(case_id), "graph.layout_saved", revision.id)
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(409, "Раскладка изменена. Обновите граф перед сохранением") from error
    return {"revision": revision.revision, "state": revision.state}


@router.get("/layouts")
async def list_layouts(case_id: UUID, session: Session, limit: PageSize = 100, offset: Offset = 0):
    await require_case(session, case_id)
    revisions = await session.scalars(
        select(GraphRevision)
        .where(GraphRevision.case_id == str(case_id))
        .order_by(GraphRevision.revision.desc())
        .limit(limit)
        .offset(offset)
    )
    return [{"revision": row.revision, "created_at": row.created_at} for row in revisions]


@router.get("/layouts/{revision}")
async def get_layout(case_id: UUID, revision: int, session: Session):
    await require_case(session, case_id)
    row = await session.scalar(
        select(GraphRevision).where(
            GraphRevision.case_id == str(case_id), GraphRevision.revision == revision
        )
    )
    if row is None:
        raise HTTPException(404, "Раскладка не найдена")
    return {"revision": row.revision, "state": row.state}


@router.get("/events", response_model=list[EventOutput])
async def graph_events(case_id: UUID, session: Session, limit: PageSize = 100, offset: Offset = 0):
    await require_case(session, case_id)
    events = await session.scalars(
        select(Event)
        .where(
            Event.case_id == str(case_id),
            or_(*(Event.kind.startswith(prefix) for prefix in ("entity.", "relation.", "graph."))),
        )
        .order_by(Event.created_at.desc(), Event.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return events.all()
