import asyncio
import json
import sys
import time
from pathlib import PurePath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Text, cast, select

from oracle_app.intelligence.files import MAX_FILE_BYTES
from oracle_app.intelligence.modules import create_registry
from oracle_app.intelligence.network import NetworkError
from oracle_app.intelligence.registry import ModuleConfig, ModuleInput, ModuleResult
from oracle_app.investigations import Offset, PageSize, Session, audit, require_case
from oracle_app.models import ModuleSetting, Observation

router = APIRouter(prefix="/api/v1", tags=["Intelligence"])
registry = create_registry()
last_run: dict[str, float] = {}
file_slots = asyncio.Semaphore(2)


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=45)
    rate_limit_seconds: int | None = Field(default=None, ge=1, le=60)


class ObservationOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    case_id: str
    module: str
    target: str
    result: dict
    created_at: str


def get_module(name: str):
    try:
        return registry.get(name)
    except KeyError as error:
        raise HTTPException(404, "Модуль не найден") from error


def config_values(setting: ModuleSetting | None) -> dict:
    if setting is None:
        return ModuleConfig().model_dump()
    return {
        "enabled": setting.enabled,
        "timeout_seconds": setting.timeout_seconds,
        "rate_limit_seconds": setting.rate_limit_seconds,
    }


async def ensure_enabled(session: Session, name: str) -> dict:
    config = config_values(await session.get(ModuleSetting, name))
    if not config["enabled"]:
        raise HTTPException(409, "Модуль отключён")
    return config


def limit_run(name: str, seconds: int = 1):
    now = time.monotonic()
    if now - last_run.get(name, float("-inf")) < seconds:
        raise HTTPException(429, f"Интервал между запросами — {seconds} с")
    last_run[name] = now


async def store_result(
    session: Session,
    case_id: UUID,
    module: str,
    target: str,
    result: ModuleResult,
    *,
    commit: bool = True,
):
    digest = result.findings.get("sha256")
    if isinstance(digest, str):
        matches = await session.scalars(
            select(Observation.id)
            .where(
                Observation.case_id == str(case_id),
                Observation.result["findings"]["sha256"].as_string() == digest,
            )
            .limit(100)
        )
        result.findings["duplicate_observations"] = list(matches)
    observation = Observation(
        case_id=str(case_id), module=module, target=target, result=result.model_dump(mode="json")
    )
    session.add(observation)
    await session.flush()
    audit(session, str(case_id), "intelligence.completed", observation.id)
    if commit:
        await session.commit()
    return observation


@router.get("/intelligence/modules")
async def list_modules(session: Session):
    settings = {
        row.name: config_values(row) for row in (await session.scalars(select(ModuleSetting))).all()
    }
    return [
        {**module.manifest(), **settings.get(module.name, config_values(None))}
        for module in registry.modules.values()
    ]


@router.patch("/intelligence/modules/{name}")
async def set_module(name: str, payload: SettingsPatch, session: Session):
    module = get_module(name)
    setting = await session.get(ModuleSetting, name)
    values = config_values(setting)
    values.update(payload.model_dump(exclude_unset=True, exclude_none=True))
    if setting is None:
        setting = ModuleSetting(name=name, **values)
        session.add(setting)
    else:
        for key, value in values.items():
            setattr(setting, key, value)
    await session.commit()
    return {**module.manifest(), **values}


@router.get("/cases/{case_id}/observations", response_model=list[ObservationOutput])
async def list_observations(
    case_id: UUID,
    session: Session,
    limit: PageSize = 100,
    offset: Offset = 0,
    q: Annotated[str, Query(max_length=200)] = "",
):
    await require_case(session, case_id)
    statement = select(Observation).where(Observation.case_id == str(case_id))
    if q:
        statement = statement.where(
            cast(Observation.result, Text).contains(q, autoescape=True)
            | Observation.target.contains(q, autoescape=True)
        )
    rows = await session.scalars(
        statement.order_by(Observation.created_at.desc(), Observation.id)
        .limit(limit)
        .offset(offset)
    )
    return rows.all()


@router.post("/cases/{case_id}/intelligence/{name}", response_model=ObservationOutput)
async def run_module(case_id: UUID, name: str, payload: ModuleInput, session: Session):
    return await execute_module(case_id, name, payload, session, commit=True)


async def execute_module(
    case_id: UUID, name: str, payload: ModuleInput, session: Session, *, commit: bool
):
    case = await require_case(session, case_id)
    module = get_module(name)
    config = await ensure_enabled(session, name)
    if module.file or module.run is None:
        raise HTTPException(422, "Для модуля требуется файл")
    limit_run(name, config["rate_limit_seconds"])
    try:
        async with asyncio.timeout(config["timeout_seconds"]):
            result = await module.run(payload, case.scope)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except (NetworkError, TimeoutError) as error:
        raise HTTPException(502, str(error) or "Превышено время ожидания") from error
    return await store_result(session, case_id, name, payload.target, result, commit=commit)


@router.post("/cases/{case_id}/intelligence/{name}/file", response_model=ObservationOutput)
async def run_file(
    case_id: UUID,
    name: str,
    request: Request,
    session: Session,
    filename: Annotated[str, Query(min_length=1, max_length=200)],
):
    await require_case(session, case_id)
    module = get_module(name)
    config = await ensure_enabled(session, name)
    if name not in {"image", "document"} or not module.file:
        raise HTTPException(422, "Модуль не принимает файлы")
    if "/" in filename or "\\" in filename or filename in {".", ".."}:
        raise HTTPException(422, "Недопустимое имя файла")
    filename = PurePath(filename).name
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_FILE_BYTES:
            raise HTTPException(413, "Файл превышает 10 МБ")
        content.extend(chunk)
    if not content:
        raise HTTPException(422, "Файл пуст")
    limit_run(name, config["rate_limit_seconds"])

    def parse():
        import subprocess

        try:
            process = subprocess.run(
                [sys.executable, "-m", "oracle_app.intelligence.file_worker", name, filename],
                input=bytes(content),
                capture_output=True,
                timeout=min(20, config["timeout_seconds"]),
                check=True,
            )
            return json.loads(process.stdout)
        except (subprocess.SubprocessError, ValueError) as error:
            raise ValueError("Не удалось обработать файл за отведённое время") from error

    try:
        if file_slots.locked():
            raise HTTPException(429, "Обработка файлов занята. Повторите позже.")
        async with file_slots:
            result = await asyncio.to_thread(parse)
        if "error" in result:
            raise ValueError(result["error"])
        parsed = ModuleResult.model_validate(result)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return await store_result(session, case_id, name, filename, parsed)
