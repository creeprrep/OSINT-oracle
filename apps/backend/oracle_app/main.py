import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from oracle_app.ai.api import router as ai_router
from oracle_app.config import Settings
from oracle_app.database import create_engine
from oracle_app.graph import router as graph_router
from oracle_app.intelligence.api import router as intelligence_router
from oracle_app.investigations import router as investigations_router
from oracle_app.tasks import TaskEngine
from oracle_app.tasks import router as task_router

logger = logging.getLogger(__name__)
SCHEMA_REVISION = "0013_graph_apply"


class Health(BaseModel):
    status: str


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        _app.state.task_engine = TaskEngine(_app.state.sessions, settings)
        try:
            await _app.state.task_engine.start()
        except SQLAlchemyError:
            logger.warning("Очередь недоступна до обновления схемы базы")
        try:
            yield
        finally:
            await _app.state.task_engine.close()
            await engine.dispose()

    app = FastAPI(title="ORACLE API", version="0.1.0", lifespan=lifespan)
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    app.state.allowed_origins = settings.allowed_origins
    app.state.settings = settings
    app.include_router(investigations_router)
    app.include_router(intelligence_router)
    app.include_router(graph_router)
    app.include_router(task_router)
    app.include_router(ai_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            if origin not in settings.allowed_origins:
                return error_response(403, "origin_denied", "Источник запроса запрещён")
        return await call_next(request)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, error: StarletteHTTPException):
        return error_response(error.status_code, "http_error", str(error.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _error: RequestValidationError):
        return error_response(422, "validation_error", "Проверьте параметры запроса")

    @app.get("/api/v1/health", response_model=Health)
    async def health() -> Health:
        return Health(status="ok")

    @app.get("/api/v1/ready", response_model=Health)
    async def ready():
        try:
            async with engine.connect() as connection:
                revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))
            if revision != SCHEMA_REVISION:
                return error_response(503, "schema_unavailable", "Требуется обновление схемы базы")
        except SQLAlchemyError:
            logger.warning("База данных недоступна для проверки готовности")
            return error_response(503, "database_unavailable", "База данных недоступна")
        return Health(status="ready")

    return app


app = create_app()
