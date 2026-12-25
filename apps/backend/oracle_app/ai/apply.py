"""Применение проверенных человеком предложений графа."""

from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, tuple_, update
from sqlalchemy.exc import IntegrityError

from oracle_app.ai.agents import AgentResult
from oracle_app.investigations import audit, graph_snapshot, require_case
from oracle_app.models import AgentRun, Case, Entity, Note, Relation, utc_now
from oracle_app.schemas import EntityInput, RelationInput


async def apply_graph_proposals(case_id, run_id, session):
    await require_case(session, case_id)
    await session.execute(select(Case.id).where(Case.id == str(case_id)).with_for_update())
    run = await session.get(AgentRun, str(run_id))
    if run is None or run.case_id != str(case_id):
        raise HTTPException(404, "Результат анализа не найден")
    if run.agent != "graph" or run.review_status != "accepted":
        raise HTTPException(409, "Сначала отметьте результат графа проверенным")
    try:
        result = AgentResult.model_validate(run.result)
    except ValidationError as error:
        raise HTTPException(409, "Некорректные предложения графа") from error
    if not result.proposed_entities and not result.proposed_relations:
        raise HTTPException(409, "В результате нет предложений для добавления")

    try:
        claimed = await session.execute(
            update(AgentRun)
            .where(
                AgentRun.id == str(run_id),
                AgentRun.case_id == str(case_id),
                AgentRun.review_status == "accepted",
                AgentRun.graph_applied_at.is_(None),
            )
            .values(graph_applied_at=utc_now())
        )
        if claimed.rowcount == 0:
            raise HTTPException(409, "Предложения уже добавлены или результат изменился")

        sources = {str(identifier) for identifier in result.source_ids}
        if sources:
            available = set()
            for model in (Entity, Relation, Note):
                available.update(
                    (
                        await session.scalars(
                            select(model.id)
                            .where(model.case_id == str(case_id), model.id.in_(sources))
                            .with_for_update()
                        )
                    ).all()
                )
            if available != sources:
                raise HTTPException(409, "Источник предложения удалён или недоступен")

        values = [(proposal.type, proposal.value) for proposal in result.proposed_entities]
        if len(set(values)) != len(values):
            raise HTTPException(409, "В предложениях есть повторяющиеся объекты")
        if values and await session.scalar(
            select(Entity.id)
            .where(Entity.case_id == str(case_id), tuple_(Entity.type, Entity.value).in_(values))
            .limit(1)
        ):
            raise HTTPException(409, "Предложенный объект уже существует в деле")

        proposed_ids = [proposal.id for proposal in result.proposed_entities]
        if len(set(proposed_ids)) != len(proposed_ids):
            raise HTTPException(409, "В предложениях есть повторяющиеся обозначения")
        existing_ids = set()
        for relation in result.proposed_relations:
            for endpoint in (relation.source, relation.target):
                if endpoint not in proposed_ids:
                    try:
                        existing_ids.add(str(UUID(endpoint)))
                    except ValueError as error:
                        raise HTTPException(409, "Объект связи не найден") from error
        if existing_ids:
            found = set(
                (
                    await session.scalars(
                        select(Entity.id)
                        .where(Entity.case_id == str(case_id), Entity.id.in_(existing_ids))
                        .with_for_update()
                    )
                ).all()
            )
            if found != existing_ids:
                raise HTTPException(409, "Объект связи удалён или недоступен")

        origin = f"AI-анализ {run_id}"
        entities = [
            Entity(
                case_id=str(case_id),
                **EntityInput(
                    type=proposal.type,
                    value=proposal.value,
                    description=proposal.explanation,
                    source=origin,
                    verification="unverified",
                ).model_dump(mode="json"),
            )
            for proposal in result.proposed_entities
        ]
        session.add_all(entities)
        await session.flush()
        mapping = dict(zip(proposed_ids, (entity.id for entity in entities), strict=True))
        for entity in entities:
            audit(
                session,
                str(case_id),
                "entity.created",
                entity.id,
                {"before": None, "after": graph_snapshot(entity)},
            )

        relations = []
        relation_keys = []
        for proposal in result.proposed_relations:
            source = mapping.get(proposal.source, proposal.source)
            target = mapping.get(proposal.target, proposal.target)
            if source == target:
                raise HTTPException(409, "Объекты связи должны различаться")
            relation_keys.append((source, target, proposal.type))
            payload = RelationInput(
                source_id=source,
                target_id=target,
                type=proposal.type,
                source=origin,
                explanation=proposal.explanation,
                verification="unverified",
            )
            relations.append(Relation(case_id=str(case_id), **payload.model_dump(mode="json")))
        if len(set(relation_keys)) != len(relation_keys):
            raise HTTPException(409, "В предложениях есть повторяющиеся связи")
        if relation_keys and await session.scalar(
            select(Relation.id)
            .where(
                Relation.case_id == str(case_id),
                tuple_(Relation.source_id, Relation.target_id, Relation.type).in_(relation_keys),
            )
            .limit(1)
        ):
            raise HTTPException(409, "Предложенная связь уже существует в деле")
        session.add_all(relations)
        await session.flush()
        for relation in relations:
            audit(
                session,
                str(case_id),
                "relation.created",
                relation.id,
                {"before": None, "after": graph_snapshot(relation)},
            )
        audit(
            session,
            str(case_id),
            "ai.graph_applied",
            str(run_id),
            {
                "entities": [entity.id for entity in entities],
                "relations": [relation.id for relation in relations],
            },
        )
        await session.commit()
        await session.refresh(run)
        return run
    except (HTTPException, ValidationError, IntegrityError) as error:
        await session.rollback()
        if isinstance(error, HTTPException):
            raise
        raise HTTPException(
            409, "Не удалось добавить предложения: данные дела изменились"
        ) from error
