from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ModuleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    target: str = Field(min_length=1, max_length=2000)
    selector: str = Field(default="", max_length=100)
    urls: list[str] = Field(default_factory=list, max_length=5)


class ModuleConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    timeout_seconds: int = Field(default=45, ge=5, le=45)
    rate_limit_seconds: int = Field(default=1, ge=1, le=60)


class ModuleResult(BaseModel):
    summary: str
    findings: dict[str, Any]
    sources: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class Module:
    name: str
    title: str
    description: str
    entity_types: tuple[str, ...]
    permissions: tuple[str, ...]
    run: Callable[..., Awaitable[ModuleResult]] | None = None
    file: bool = False

    def manifest(self) -> dict:
        return {
            "name": self.name,
            "title": self.title,
            "version": "1.0",
            "description": self.description,
            "entity_types": self.entity_types,
            "permissions": self.permissions,
            "input_schema": ModuleInput.model_json_schema(),
            "output_schema": ModuleResult.model_json_schema(),
            "config_schema": ModuleConfig.model_json_schema(),
            "rate_limit_seconds": 1,
            "healthy": True,
            "file": self.file,
        }


class Registry:
    def __init__(self):
        self.modules: dict[str, Module] = {}

    def register(self, module: Module):
        if module.name in self.modules:
            raise ValueError("Модуль уже зарегистрирован")
        self.modules[module.name] = module

    def get(self, name: str) -> Module:
        return self.modules[name]
