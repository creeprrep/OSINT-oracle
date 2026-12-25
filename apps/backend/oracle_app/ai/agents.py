"""Реестр ролей анализа и проверка результатов модели."""

from typing import get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from oracle_app.schemas import EntityType, RelationType

AGENTS = {
    "coordinator": "Составь план проверки и выдели ограничения.",
    "analysis": "Проанализируй данные и отдели факты от гипотез.",
    "verification": "Найди неподтверждённые утверждения и противоречия.",
    "graph": "Предложи объекты и связи, объясни основание каждого предложения. "
    "В proposed_entities укажи id (P1, P2 и далее), type, value и explanation. "
    "В proposed_relations укажи source, target, type и explanation: концы связи — "
    "обозначения объектов из дела E1, E2 или предложений P1, P2. "
    "Не повторяй объекты из дела и не создавай предложения без оснований; "
    "пустые массивы допустимы. Типы связей: " + ", ".join(get_args(RelationType)) + ".",
    "report": "Подготовь краткое резюме с ограничениями и источниками.",
}


class ProposedEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(pattern=r"^P[1-9][0-9]*$", max_length=10)
    type: EntityType
    value: str = Field(min_length=1, max_length=500)
    explanation: str = Field(min_length=1, max_length=2000)


class ProposedRelation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: str = Field(min_length=1, max_length=36)
    target: str = Field(min_length=1, max_length=36)
    type: RelationType
    explanation: str = Field(min_length=1, max_length=2000)


class AgentResult(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    summary: str = Field(min_length=1, max_length=5000)
    findings: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=20)
    source_ids: list[UUID] = Field(default_factory=list, max_length=20)
    proposed_entities: list[ProposedEntity] = Field(default_factory=list, max_length=20)
    proposed_relations: list[ProposedRelation] = Field(default_factory=list, max_length=20)


GRAPH_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "findings": {"type": "array", "items": {"type": "string"}},
        "limitations": {"type": "array", "items": {"type": "string"}},
        "source_ids": {"type": "array", "items": {"type": "string"}},
        "proposed_entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    key: {"type": "string"} for key in ("id", "type", "value", "explanation")
                }
                | {"type": {"type": "string", "enum": list(get_args(EntityType))}},
                "required": ["id", "type", "value", "explanation"],
            },
        },
        "proposed_relations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    key: {"type": "string"} for key in ("source", "target", "type", "explanation")
                }
                | {"type": {"type": "string", "enum": list(get_args(RelationType))}},
                "required": ["source", "target", "type", "explanation"],
            },
        },
    },
    "required": ["summary", "findings", "limitations", "source_ids"],
}
