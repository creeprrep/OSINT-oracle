"""Ограниченный реестр инструментов для работы с данными дела."""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession


class ToolError(Exception):
    pass


class EmptyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Callable[[UUID, AsyncSession], Awaitable[dict[str, Any]]]] = {}

    def register(self, name: str, function: Callable[[UUID, AsyncSession], Awaitable[dict]]):
        if not name or name in self._tools:
            raise ValueError("Некорректное или повторное имя инструмента")
        self._tools[name] = function

    def validate(self, name: str, arguments: dict):
        if name not in self._tools:
            raise ToolError("Инструмент не разрешён")
        try:
            EmptyInput.model_validate(arguments)
        except ValidationError as error:
            raise ToolError("Недопустимые параметры инструмента") from error

    async def execute(self, name: str, arguments: dict, case_id: UUID, session: AsyncSession):
        self.validate(name, arguments)
        return await self._tools[name](case_id, session)
