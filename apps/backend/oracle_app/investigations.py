import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oracle_app.database import Base
from oracle_app.models import Case, Entity, Event, Note, Relation
from oracle_app.schemas import (
    CaseInput,
    CaseOutput,
    EntityInput,
    EntityOutput,
    EventOutput,
    NoteInput,
    NoteOutput,
    RelationInput,
    RelationOutput,
)

router = APIRouter(prefix="/api/v1/cases", tags=["Расследования"])


async def get_session(request: Request):
    factory: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with factory() as session:
        yield session


Session = Annotated[AsyncSession, Depends(get_session)]
PageSize = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


async def require_case(session: AsyncSession, case_id: UUID) -> Case:
    case = await session.get(Case, str(case_id))
    if case is None:
        raise HTTPException(404, "Расследование не найдено")
    return case


async def require_record(session: AsyncSession, model: type[Base], case_id: UUID, record_id: UUID):
    record = await session.scalar(
        select(model).where(model.id == str(record_id), model.case_id == str(case_id))
    )
    if record is None:
        raise HTTPException(404, "Запись не найдена в расследовании")
    return record


def audit(
    session: AsyncSession, case_id: str, kind: str, resource_id: str, details: dict | None = None
):
    session.add(Event(case_id=case_id, kind=kind, resource_id=resource_id, details=details))


def graph_snapshot(record) -> dict | None:
    if isinstance(record, Entity):
        return EntityOutput.model_validate(record).model_dump(mode="json")
    if isinstance(record, Relation):
        return RelationOutput.model_validate(record).model_dump(mode="json")
    return None


async def save(session: AsyncSession, record, case_id: str | None, kind: str, before=None):
    session.add(record)
    await session.flush()
    after = graph_snapshot(record)
    details = {"before": before, "after": after} if after is not None else None
    audit(session, case_id or record.id, kind, record.id, details)
    await session.commit()
    return record


async def validate_relation(session: AsyncSession, case_id: UUID, payload: RelationInput):
    for entity_id in (payload.source_id, payload.target_id):
        await require_record(session, Entity, case_id, entity_id)


@router.get("", response_model=list[CaseOutput])
async def list_cases(session: Session, limit: PageSize = 100, offset: Offset = 0):
    result = await session.scalars(
        select(Case).order_by(Case.updated_at.desc(), Case.id).limit(limit).offset(offset)
    )
    return result.all()


@router.post("", response_model=CaseOutput, status_code=201)
async def create_case(payload: CaseInput, session: Session):
    return await save(session, Case(**payload.model_dump(mode="json")), None, "case.created")


@router.get("/{case_id}", response_model=CaseOutput)
async def get_case(case_id: UUID, session: Session):
    return await require_case(session, case_id)


@router.put("/{case_id}", response_model=CaseOutput)
async def update_case(case_id: UUID, payload: CaseInput, session: Session):
    case = await require_case(session, case_id)
    for key, value in payload.model_dump(mode="json").items():
        setattr(case, key, value)
    return await save(session, case, str(case_id), "case.updated")


@router.delete("/{case_id}", status_code=204)
async def delete_case(case_id: UUID, session: Session):
    await session.delete(await require_case(session, case_id))
    await session.commit()
    return Response(status_code=204)


async def list_records(
    session: AsyncSession, model: type[Base], case_id: UUID, limit: int, offset: int
):
    await require_case(session, case_id)
    result = await session.scalars(
        select(model)
        .where(model.case_id == str(case_id))
        .order_by(model.created_at.desc(), model.id)
        .limit(limit)
        .offset(offset)
    )
    return result.all()


async def create_record(
    session: AsyncSession, model: type[Base], case_id: UUID, payload: BaseModel, kind: str
):
    await require_case(session, case_id)
    if isinstance(payload, RelationInput):
        await validate_relation(session, case_id, payload)
    record = model(case_id=str(case_id), **payload.model_dump(mode="json"))
    return await save(session, record, str(case_id), kind + ".created")


async def update_record(
    session: AsyncSession,
    model: type[Base],
    case_id: UUID,
    record_id: UUID,
    payload: BaseModel,
    kind: str,
):
    record = await require_record(session, model, case_id, record_id)
    before = graph_snapshot(record)
    if isinstance(payload, RelationInput):
        await validate_relation(session, case_id, payload)
    for key, value in payload.model_dump(mode="json").items():
        setattr(record, key, value)
    return await save(session, record, str(case_id), kind + ".updated", before)


async def delete_record(
    session: AsyncSession, model: type[Base], case_id: UUID, record_id: UUID, kind: str
):
    record = await require_record(session, model, case_id, record_id)
    before = graph_snapshot(record)
    if model is Entity:
        linked = await session.scalars(
            select(Relation).where(
                Relation.case_id == str(case_id),
                (Relation.source_id == str(record_id)) | (Relation.target_id == str(record_id)),
            )
        )
        for relation in linked:
            audit(
                session,
                str(case_id),
                "relation.deleted",
                relation.id,
                {"before": graph_snapshot(relation), "after": None},
            )
    await session.delete(record)
    audit(
        session,
        str(case_id),
        kind + ".deleted",
        str(record_id),
        {"before": before, "after": None} if before is not None else None,
    )
    await session.commit()
    return Response(status_code=204)


@router.get("/{case_id}/events", response_model=list[EventOutput])
async def list_events(case_id: UUID, session: Session, limit: PageSize = 100, offset: Offset = 0):
    return await list_records(session, Event, case_id, limit, offset)


@router.get("/{case_id}/entities", response_model=list[EntityOutput])
async def list_entities(
    case_id: UUID,
    session: Session,
    limit: PageSize = 100,
    offset: Offset = 0,
    q: Annotated[str, Query(max_length=200)] = "",
    entity_type: Annotated[str, Query(max_length=40)] = "",
):
    await require_case(session, case_id)
    statement = select(Entity).where(Entity.case_id == str(case_id))
    if q:
        statement = statement.where(
            Entity.value.contains(q, autoescape=True)
            | Entity.display_name.contains(q, autoescape=True)
        )
    if entity_type:
        statement = statement.where(Entity.type == entity_type)
    result = await session.scalars(
        statement.order_by(Entity.created_at.desc(), Entity.id).limit(limit).offset(offset)
    )
    return result.all()


@router.post("/{case_id}/entities", response_model=EntityOutput, status_code=201)
async def create_entity(case_id: UUID, payload: EntityInput, session: Session):
    return await create_record(session, Entity, case_id, payload, "entity")


@router.put("/{case_id}/entities/{record_id}", response_model=EntityOutput)
async def update_entity(case_id: UUID, record_id: UUID, payload: EntityInput, session: Session):
    return await update_record(session, Entity, case_id, record_id, payload, "entity")


@router.delete("/{case_id}/entities/{record_id}", status_code=204)
async def delete_entity(case_id: UUID, record_id: UUID, session: Session):
    return await delete_record(session, Entity, case_id, record_id, "entity")


@router.get("/{case_id}/relations", response_model=list[RelationOutput])
async def list_relations(
    case_id: UUID, session: Session, limit: PageSize = 100, offset: Offset = 0
):
    return await list_records(session, Relation, case_id, limit, offset)


@router.post("/{case_id}/relations", response_model=RelationOutput, status_code=201)
async def create_relation(case_id: UUID, payload: RelationInput, session: Session):
    return await create_record(session, Relation, case_id, payload, "relation")


@router.put("/{case_id}/relations/{record_id}", response_model=RelationOutput)
async def update_relation(case_id: UUID, record_id: UUID, payload: RelationInput, session: Session):
    return await update_record(session, Relation, case_id, record_id, payload, "relation")


@router.delete("/{case_id}/relations/{record_id}", status_code=204)
async def delete_relation(case_id: UUID, record_id: UUID, session: Session):
    return await delete_record(session, Relation, case_id, record_id, "relation")


@router.get("/{case_id}/notes", response_model=list[NoteOutput])
async def list_notes(case_id: UUID, session: Session, limit: PageSize = 100, offset: Offset = 0):
    return await list_records(session, Note, case_id, limit, offset)


@router.post("/{case_id}/notes", response_model=NoteOutput, status_code=201)
async def create_note(case_id: UUID, payload: NoteInput, session: Session):
    return await create_record(session, Note, case_id, payload, "note")


@router.put("/{case_id}/notes/{record_id}", response_model=NoteOutput)
async def update_note(case_id: UUID, record_id: UUID, payload: NoteInput, session: Session):
    return await update_record(session, Note, case_id, record_id, payload, "note")


@router.delete("/{case_id}/notes/{record_id}", status_code=204)
async def delete_note(case_id: UUID, record_id: UUID, session: Session):
    return await delete_record(session, Note, case_id, record_id, "note")


class MergeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_id: UUID


@router.get("/{case_id}/entities/{record_id}/duplicates", response_model=list[EntityOutput])
async def find_duplicates(case_id: UUID, record_id: UUID, session: Session):
    entity = await require_record(session, Entity, case_id, record_id)
    matches = await session.scalars(
        select(Entity)
        .where(
            Entity.case_id == str(case_id),
            Entity.id != str(record_id),
            Entity.type == entity.type,
            func.lower(Entity.value) == func.lower(entity.value),
        )
        .limit(200)
    )
    return matches.all()


@router.post("/{case_id}/entities/{record_id}/merge", response_model=EntityOutput)
async def merge_entity(case_id: UUID, record_id: UUID, payload: MergeInput, session: Session):
    if record_id == payload.target_id:
        raise HTTPException(422, "Выберите другой объект")
    source = await require_record(session, Entity, case_id, record_id)
    target = await require_record(session, Entity, case_id, payload.target_id)
    snapshot = EntityOutput.model_validate(source).model_dump(mode="json")
    note = Note(
        case_id=str(case_id),
        title="Объединённый объект " + str(record_id),
        body=json.dumps(snapshot, ensure_ascii=False, indent=2),
    )
    session.add(note)
    await session.flush()
    audit(session, str(case_id), "note.created", note.id)
    relations = await session.scalars(
        select(Relation).where(
            Relation.case_id == str(case_id),
            (Relation.source_id == str(record_id)) | (Relation.target_id == str(record_id)),
        )
    )
    for relation in relations:
        before = graph_snapshot(relation)
        if relation.source_id == str(record_id):
            relation.source_id = str(payload.target_id)
        if relation.target_id == str(record_id):
            relation.target_id = str(payload.target_id)
        if relation.source_id == relation.target_id:
            audit(
                session,
                str(case_id),
                "relation.deleted",
                relation.id,
                {"before": before, "after": None},
            )
            await session.delete(relation)
        else:
            audit(
                session,
                str(case_id),
                "relation.updated",
                relation.id,
                {"before": before, "after": graph_snapshot(relation)},
            )
    await session.flush()
    await session.delete(source)
    audit(
        session,
        str(case_id),
        "entity.merged",
        str(record_id),
        {"before": snapshot, "after": None, "target_id": str(payload.target_id)},
    )
    await session.commit()
    return target


@router.get("/{case_id}/entities/{record_id}", response_model=EntityOutput)
async def get_entity(case_id: UUID, record_id: UUID, session: Session):
    return await require_record(session, Entity, case_id, record_id)


@router.get("/{case_id}/relations/{record_id}", response_model=RelationOutput)
async def get_relation(case_id: UUID, record_id: UUID, session: Session):
    return await require_record(session, Relation, case_id, record_id)


@router.get("/{case_id}/notes/{record_id}", response_model=NoteOutput)
async def get_note(case_id: UUID, record_id: UUID, session: Session):
    return await require_record(session, Note, case_id, record_id)


class CaseSummary(BaseModel):
    entities: int
    verified_entities: int
    relations: int
    notes: int
    events: int


@router.get("/{case_id}/summary", response_model=CaseSummary)
async def case_summary(case_id: UUID, session: Session):
    await require_case(session, case_id)

    async def count(model, *conditions):
        return (
            await session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.case_id == str(case_id), *conditions)
            )
            or 0
        )

    return CaseSummary(
        entities=await count(Entity),
        verified_entities=await count(Entity, Entity.verification == "verified"),
        relations=await count(Relation),
        notes=await count(Note),
        events=await count(Event),
    )
