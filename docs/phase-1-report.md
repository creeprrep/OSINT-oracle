# Phase 1 — отчёт о завершении

## Реализовано

- FastAPI с /api/v1/health и /api/v1/ready, проверкой ревизии базы и обработкой ошибок.
- Конфигурация Pydantic Settings, асинхронный SQLAlchemy, SQLite, внешние ключи и миграция Alembic.
- Ограничения Host и Origin для локального API.
- React/Vite с TypeScript strict, Tailwind, компонентом кнопки в стиле shadcn/ui, TanStack Query и Zustand.
- Адаптивная навигация и обзор состояния API. Данные дел и рабочий граф относятся к следующим фазам.
- Скрипты Windows, Docker Compose и workflow GitHub Actions.

## Файлы

- apps/backend/oracle_app — конфигурация, база и API.
- apps/backend/migrations — окружение Alembic и начальная миграция.
- apps/backend/tests — тесты API, конфигурации и миграций.
- apps/backend/pyproject.toml и requirements.lock — зависимости и проверки.
- apps/frontend/src — интерфейс, API-клиент, состояние навигации и тесты.
- apps/frontend/e2e и playwright.config.ts — сквозная проверка.
- apps/frontend/package*.json, tsconfig и конфигурации Vite, ESLint, Prettier — сборка и проверки.
- scripts/setup.ps1, scripts/start.ps1 — установка и запуск.
- .github/workflows/ci.yml, Dockerfile в обоих приложениях, docker-compose.yml и .dockerignore — автоматизация.
- .env.example — пример конфигурации.

Обновлены README.md, CHANGELOG.md, .gitignore, docs/api.md, docs/testing.md и docs/progress.md.

## Решения

Backend остаётся одним процессом. Миграции применяются перед запуском. Проверка готовности сравнивает ревизию Alembic с ожидаемой. UI получает состояние через API и повторяет запрос каждые 30 секунд. Сквозной тест использует отдельные порты и тестовую базу.

## Проверки

Выполнены на Windows с Python 3.14.6 и Node.js 24.16.0.

| Команда | Результат |
|---|---|
| pip check | Успешно |
| ruff check ., ruff format --check . | Успешно |
| pytest -q | 7 пройдено |
| npm ci | Успешно |
| npm run lint, npm run format:check, npm run typecheck | Успешно |
| npm test | 2 пройдено |
| npm run build | Успешно |
| npm run test:e2e | 1 пройдено, Chromium и реальный API |
| docker compose config --quiet | Успешно |

## Проблемы и ограничения

Исправлен возврат undefined из запроса TanStack Query. Сквозной тест перенесён с занятого порта 8000 на отдельные порты. Для локальных сокетов Windows потребовалось разрешение среды выполнения.

Docker daemon недоступен из текущей среды, поэтому контейнеры не запускались. CI подготовлен, удалённый запуск не проверен. Репозиторий не имеет remote и настроенной Git identity, поэтому PR и коммит не созданы. Скрипты PowerShell подготовлены, полный интерактивный запуск через них отдельно не проверялся. Сквозной тест проверил запуск обоих сервисов напрямую.

## Запуск

Из корня выполните ./scripts/setup.ps1, затем ./scripts/start.ps1. При занятом порте API передайте -BackendPort 18000. Подробности в README.md.

## Следующая фаза

Phase 2 предусматривает CRUD расследований, объектов, связей и заметок, теги, события и рабочее пространство. Начало требует подтверждения пользователя.

