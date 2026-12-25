"""Очередь сетевых исследований в локальном процессе."""

import asyncio
import base64
import json
import logging
import sys
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from oracle_app.ai.agents import AGENTS
from oracle_app.ai.api import AgentInput, execute_agent
from oracle_app.ai.workflow import execute_workflow
from oracle_app.intelligence.api import ensure_enabled, execute_module, get_module, store_result
from oracle_app.intelligence.files import MAX_FILE_BYTES
from oracle_app.intelligence.progress import progress_reporter
from oracle_app.intelligence.registry import ModuleInput, ModuleResult
from oracle_app.investigations import Session, require_case
from oracle_app.models import Case, InvestigationTask, TaskLog

router = APIRouter(prefix="/api/v1/cases/{case_id}/tasks", tags=["Задачи"])
logger = logging.getLogger(__name__)


@router.websocket("/stream")
async def task_stream(websocket: WebSocket, case_id: UUID):
    if websocket.headers.get("origin") not in websocket.app.state.allowed_origins:
        await websocket.close(code=1008)
        return
    async with websocket.app.state.sessions() as session:
        if await session.get(Case, str(case_id)) is None:
            await websocket.close(code=1008)
            return
    await websocket.accept()
    previous = None
    try:
        while True:
            async with websocket.app.state.sessions() as session:
                tasks = (
                    await session.scalars(
                        select(InvestigationTask)
                        .where(InvestigationTask.case_id == str(case_id))
                        .order_by(InvestigationTask.created_at.desc())
                        .limit(100)
                    )
                ).all()
                snapshot = [
                    TaskOutput.model_validate(task).model_dump(mode="json") for task in tasks
                ]
            if snapshot != previous:
                await websocket.send_json(snapshot)
                previous = snapshot
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=1)
            except TimeoutError:
                pass
    except WebSocketDisconnect:
        return


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    module: str = Field(min_length=1, max_length=40)
    input: ModuleInput


class TaskOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    case_id: str
    module: str
    status: str
    attempts: int
    progress: int
    error: str
    observation_id: str | None
    created_at: str
    updated_at: str


async def execute_file(task: InvestigationTask, session):
    config = await ensure_enabled(session, task.module)
    content = base64.b64decode(task.payload["content"], validate=True)
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "oracle_app.intelligence.file_worker",
        task.module,
        task.payload["filename"],
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, _ = await asyncio.wait_for(
            process.communicate(content), timeout=min(20, config["timeout_seconds"])
        )
    except asyncio.CancelledError, TimeoutError:
        if process.returncode is None:
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise HTTPException(422, "Не удалось обработать файл")
    try:
        result = json.loads(stdout)
        if "error" in result:
            raise HTTPException(422, str(result["error"]))
        parsed = ModuleResult.model_validate(result)
    except (ValueError, TypeError) as error:
        raise HTTPException(422, "Некорректный результат обработки файла") from error
    return await store_result(
        session, UUID(task.case_id), task.module, task.payload["filename"], parsed, commit=False
    )


class TaskEngine:
    def __init__(self, sessions, settings):
        self.sessions = sessions
        self.settings = settings
        self.queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self.workers: list[asyncio.Task] = []
        self.running: dict[str, asyncio.Task] = {}
        self.lock = asyncio.Lock()

    async def start(self):
        async with self.sessions() as session:
            await session.execute(
                update(InvestigationTask)
                .where(InvestigationTask.status.in_(["queued", "running"]))
                .values(status="interrupted", error="Сервер был перезапущен")
            )
            await session.commit()
        self.workers = [asyncio.create_task(self.worker()) for _ in range(2)]

    async def close(self):
        for worker in self.workers:
            worker.cancel()
        await asyncio.gather(*self.workers, return_exceptions=True)

    async def worker(self):
        while True:
            task_id = await self.queue.get()
            try:
                execution = asyncio.create_task(self.execute(task_id))
                self.running[task_id] = execution
                try:
                    await execution
                except asyncio.CancelledError:
                    if asyncio.current_task().cancelling():
                        raise
                except Exception:
                    logger.exception("Ошибка обработчика задачи %s", task_id)
            finally:
                self.running.pop(task_id, None)
                self.queue.task_done()

    async def execute(self, task_id: str):
        async with self.sessions() as session:
            try:
                async with self.lock:
                    task = await session.get(InvestigationTask, task_id)
                    if task is None or task.status != "queued":
                        return
                    task.status = "running"
                    task.progress = 0
                    await session.commit()
                for attempt in range(3):
                    task.attempts += 1
                    session.add(TaskLog(task_id=task_id, message=f"Попытка {task.attempts}"))
                    await session.commit()
                    try:
                        if task.module == "ai:workflow":

                            async def record_agent_progress(message: str):
                                async with self.sessions() as log_session:
                                    log_session.add(TaskLog(task_id=task_id, message=message))
                                    await log_session.commit()

                            await execute_workflow(
                                UUID(task.case_id),
                                AgentInput.model_validate(task.payload),
                                self.settings,
                                session,
                                record_agent_progress,
                            )
                            observation = None
                        elif task.module.startswith("ai:"):
                            await execute_agent(
                                UUID(task.case_id),
                                task.module[3:],
                                AgentInput.model_validate(task.payload),
                                self.settings,
                                session,
                                commit=False,
                            )
                            observation = None
                        elif task.module in {"image", "document"}:
                            session.add(
                                TaskLog(
                                    task_id=task_id, message="Анализ файла в отдельном процессе"
                                )
                            )
                            await session.commit()
                            observation = await execute_file(task, session)
                        else:

                            async def record_progress(message: str):
                                async with self.sessions() as log_session:
                                    log_session.add(TaskLog(task_id=task_id, message=message))
                                    await log_session.commit()

                            token = progress_reporter.set(record_progress)
                            try:
                                observation = await execute_module(
                                    UUID(task.case_id),
                                    task.module,
                                    ModuleInput.model_validate(task.payload),
                                    session,
                                    commit=False,
                                )
                            finally:
                                progress_reporter.reset(token)
                        break
                    except HTTPException as error:
                        if error.status_code not in {429, 502, 503, 504} or attempt == 2:
                            raise
                        await session.rollback()
                        task = await session.get(InvestigationTask, task_id)
                        if task is None:
                            return
                        session.add(
                            TaskLog(task_id=task_id, message="Временная ошибка. Ожидание повтора")
                        )
                        await session.commit()
                        await asyncio.sleep(2 ** (attempt + 1))
                task.observation_id = observation.id if observation else None
                task.status = "completed"
                task.progress = 100
                session.add(TaskLog(task_id=task_id, message="Исследование завершено"))
            except asyncio.CancelledError:
                await session.rollback()
                task = await session.get(InvestigationTask, task_id)
                if task:
                    task.status = "cancelled"
                    session.add(TaskLog(task_id=task_id, message="Задача отменена"))
                    await session.commit()
                raise
            except HTTPException as error:
                await session.rollback()
                task = await session.get(InvestigationTask, task_id)
                if task is None:
                    return
                task.status = "failed"
                task.error = str(error.detail)
                session.add(TaskLog(task_id=task_id, message="Исследование завершилось ошибкой"))
            except Exception:
                await session.rollback()
                task = await session.get(InvestigationTask, task_id)
                if task is None:
                    return
                task.status = "failed"
                task.error = "Не удалось выполнить исследование"
                session.add(TaskLog(task_id=task_id, message="Исследование завершилось ошибкой"))
            if task:
                await session.commit()


@router.post("", status_code=201, response_model=TaskOutput)
async def create_task(case_id: UUID, payload: TaskInput, request: Request, session: Session):
    await require_case(session, case_id)
    module = get_module(payload.module)
    await ensure_enabled(session, payload.module)
    if module.file or module.run is None:
        raise HTTPException(422, "Файловые модули пока не поддерживаются очередью")
    engine: TaskEngine = request.app.state.task_engine
    if not engine.workers:
        raise HTTPException(503, "Очередь недоступна. Проверьте схему базы")
    async with engine.lock:
        if engine.queue.full():
            raise HTTPException(429, "Очередь задач заполнена")
        task = InvestigationTask(
            case_id=str(case_id),
            module=payload.module,
            payload=payload.input.model_dump(mode="json"),
            status="queued",
        )
        session.add(task)
        await session.flush()
        session.add(TaskLog(task_id=task.id, message="Задача добавлена в очередь"))
        await session.commit()
        engine.queue.put_nowait(task.id)
    return task


@router.post("/file/{name}", status_code=201, response_model=TaskOutput)
async def create_file_task(
    case_id: UUID,
    name: str,
    request: Request,
    session: Session,
    filename: Annotated[str, Query(min_length=1, max_length=200)],
):
    await require_case(session, case_id)
    module = get_module(name)
    await ensure_enabled(session, name)
    if name not in {"image", "document"} or not module.file:
        raise HTTPException(422, "Модуль не принимает файлы")
    if "/" in filename or "\\" in filename or filename in {".", ".."}:
        raise HTTPException(422, "Недопустимое имя файла")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_FILE_BYTES:
            raise HTTPException(413, "Файл превышает 10 МБ")
        content.extend(chunk)
    if not content:
        raise HTTPException(422, "Файл пуст")
    engine: TaskEngine = request.app.state.task_engine
    if not engine.workers:
        raise HTTPException(503, "Очередь недоступна. Проверьте схему базы")
    async with engine.lock:
        if engine.queue.full():
            raise HTTPException(429, "Очередь задач заполнена")
        task = InvestigationTask(
            case_id=str(case_id),
            module=name,
            payload={"filename": filename, "content": base64.b64encode(content).decode("ascii")},
            status="queued",
        )
        session.add(task)
        await session.flush()
        session.add(TaskLog(task_id=task.id, message="Задача добавлена в очередь"))
        await session.commit()
        engine.queue.put_nowait(task.id)
    return task


@router.post("/agent/{name}", status_code=201, response_model=TaskOutput)
async def create_agent_task(
    case_id: UUID, name: str, payload: AgentInput, request: Request, session: Session
):
    await require_case(session, case_id)
    if name not in AGENTS and name != "workflow":
        raise HTTPException(404, "Агент не найден")
    engine: TaskEngine = request.app.state.task_engine
    if not engine.workers:
        raise HTTPException(503, "Очередь недоступна. Проверьте схему базы")
    async with engine.lock:
        if engine.queue.full():
            raise HTTPException(429, "Очередь задач заполнена")
        task = InvestigationTask(
            case_id=str(case_id),
            module="ai:" + name,
            payload=payload.model_dump(mode="json"),
            status="queued",
        )
        session.add(task)
        await session.flush()
        session.add(TaskLog(task_id=task.id, message="Анализ добавлен в очередь"))
        await session.commit()
        engine.queue.put_nowait(task.id)
    return task


@router.get("", response_model=list[TaskOutput])
async def list_tasks(case_id: UUID, session: Session):
    await require_case(session, case_id)
    return (
        await session.scalars(
            select(InvestigationTask)
            .where(InvestigationTask.case_id == str(case_id))
            .order_by(InvestigationTask.created_at.desc())
            .limit(100)
        )
    ).all()


@router.post("/{task_id}/cancel", response_model=TaskOutput)
async def cancel_task(case_id: UUID, task_id: UUID, request: Request, session: Session):
    await require_case(session, case_id)
    engine: TaskEngine = request.app.state.task_engine
    async with engine.lock:
        task = await session.get(InvestigationTask, str(task_id))
        if task is None or task.case_id != str(case_id):
            raise HTTPException(404, "Задача не найдена")
        if task.status not in {"queued", "running"}:
            raise HTTPException(409, "Задача уже завершена")
        running = engine.running.get(task.id)
        if running:
            running.cancel()
        else:
            task.status = "cancelled"
            session.add(TaskLog(task_id=task.id, message="Задача отменена"))
            await session.commit()
    if running:
        await asyncio.gather(running, return_exceptions=True)
        await session.refresh(task)
        if task.status == "queued":
            task.status = "cancelled"
            session.add(TaskLog(task_id=task.id, message="Задача отменена"))
            await session.commit()
    return task


@router.post("/{task_id}/retry", response_model=TaskOutput)
async def retry_task(case_id: UUID, task_id: UUID, request: Request, session: Session):
    await require_case(session, case_id)
    engine: TaskEngine = request.app.state.task_engine
    if not engine.workers:
        raise HTTPException(503, "Очередь недоступна. Проверьте схему базы")
    async with engine.lock:
        task = await session.get(InvestigationTask, str(task_id))
        if task is None or task.case_id != str(case_id):
            raise HTTPException(404, "Задача не найдена")
        if task.status not in {"failed", "cancelled", "interrupted"}:
            raise HTTPException(409, "Повторить можно только незавершённую задачу")
        if task.id in engine.running:
            raise HTTPException(409, "Дождитесь завершения отмены задачи")
        if engine.queue.full():
            raise HTTPException(429, "Очередь задач заполнена")
        task.status = "queued"
        task.progress = 0
        task.error = ""
        session.add(TaskLog(task_id=task.id, message="Запрошен повтор задачи"))
        await session.commit()
        engine.queue.put_nowait(task.id)
    return task


@router.get("/{task_id}/logs")
async def task_logs(case_id: UUID, task_id: UUID, session: Session):
    await require_case(session, case_id)
    task = await session.get(InvestigationTask, str(task_id))
    if task is None or task.case_id != str(case_id):
        raise HTTPException(404, "Задача не найдена")
    logs = await session.scalars(
        select(TaskLog).where(TaskLog.task_id == task.id).order_by(TaskLog.created_at, TaskLog.id)
    )
    return [{"id": row.id, "message": row.message, "created_at": row.created_at} for row in logs]
