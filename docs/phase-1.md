# Phase 1

1. Создать apps/backend и apps/frontend, конфигурацию окружения и .gitignore.
2. Настроить Python venv, pyproject.toml, lock зависимостей; FastAPI, Pydantic Settings, SQLAlchemy async, aiosqlite, Alembic, HTTPX.
3. Добавить health endpoints для процесса и базы, единый формат ошибок, CORS/Host ограничения и миграцию базовой схемы.
4. Настроить React, TypeScript strict, Vite, Tailwind, shadcn/ui, Query и Zustand. Реализовать каркас навигации и подключённый health status.
5. Добавить pytest, Ruff, Vitest, ESLint и проверку типов. Проверить миграции, ошибки конфигурации и UI состояния. Playwright подготовить для smoke-теста.
6. Добавить PowerShell запуск, .env.example, GitHub Actions для PR и основных веток. Docker Compose оставить дополнительным способом запуска.
7. Проверить lint, форматирование, типы, тесты, сборку и ручной запуск на Windows. Зафиксировать результаты и ограничения в progress.md.

Критерий готовности — backend и frontend запускаются локально, UI показывает фактическое состояние API, миграция воспроизводима, проверки проходят.

