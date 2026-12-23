from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
    model_validator,
)

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
TextValue = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)]
RequiredText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)
]
Confidence = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Status = Literal["draft", "active", "in_progress", "under_review", "completed", "archived"]
Priority = Literal["low", "normal", "high", "critical"]
Verification = Literal["unverified", "possible", "verified", "rejected"]
EntityType = Literal[
    "username",
    "email",
    "domain",
    "subdomain",
    "ip",
    "asn",
    "url",
    "public_profile",
    "organization",
    "github_repository",
    "certificate",
    "dns_record",
    "document",
    "image",
    "file_hash",
    "cve",
    "technology",
    "evidence",
    "custom",
]
RelationType = Literal[
    "resolves_to",
    "hosted_on",
    "references",
    "contains",
    "associated_with",
    "published_by",
    "observed_in",
    "possible_match",
    "verified_match",
    "custom",
]
TagList = Annotated[list[Title], Field(max_length=20)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("tags", check_fields=False)
    @classmethod
    def unique_tags(cls, tags: list[str]) -> list[str]:
        if len({tag.casefold() for tag in tags}) != len(tags):
            raise ValueError("Теги не должны повторяться")
        return tags


class CaseInput(Input):
    title: Title
    description: TextValue = ""
    goal: TextValue = ""
    scope: TextValue = ""
    priority: Priority = "normal"
    status: Status = "draft"
    tags: TagList = Field(default_factory=list)


class EntityInput(Input):
    type: EntityType
    value: RequiredText
    display_name: TextValue = Field(default="", max_length=200)
    description: TextValue = ""
    details: dict[str, JsonValue] = Field(default_factory=dict, max_length=50)
    source: TextValue = ""
    confidence: Confidence = 0
    verification: Verification = "unverified"
    tags: TagList = Field(default_factory=list)


class RelationInput(Input):
    source_id: UUID
    target_id: UUID
    type: RelationType
    directed: bool = True
    source: RequiredText
    explanation: RequiredText
    confidence: Confidence = 0
    verification: Verification = "unverified"

    @model_validator(mode="after")
    def distinct_endpoints(self):
        if self.source_id == self.target_id:
            raise ValueError("Объекты связи должны различаться")
        return self


class NoteInput(Input):
    title: Title
    body: RequiredText


class RecordOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: str
    updated_at: str


class CaseOutput(RecordOutput, CaseInput):
    pass


class EntityOutput(RecordOutput, EntityInput):
    case_id: str


class RelationOutput(RecordOutput, RelationInput):
    case_id: str


class NoteOutput(RecordOutput, NoteInput):
    case_id: str


class EventOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    kind: str
    resource_id: str
    details: dict | None = None
    created_at: str
