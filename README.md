# ORACLE

Локальная платформа исследования публичной инфраструктуры и разрешённых цифровых материалов.

## Phase 4

Во вкладке «Граф» дела доступны редактирование объектов и связей, фильтры, раскладки, история и экспорт JSON и PNG. Graph Explorer в боковой навигации открывает список дел.

## AI-помощник

AI необязателен: остальные разделы работают без модели. Чтобы пользоваться помощником, настройте провайдер в корневом `.env` по образцу `.env.example` и перезапустите backend. Для Ollama укажите `ORACLE_AI_PROVIDER=ollama`, локальный адрес `ORACLE_AI_BASE_URL` и имя установленной модели в `ORACLE_AI_MODEL`; сервер Ollama запускается отдельно. Для совместимого API используйте `ORACLE_AI_PROVIDER=openai`, адрес API и при необходимости `ORACLE_AI_API_KEY`. Не сохраняйте ключ в Git.

Чат и агенты находятся на вкладке «AI-помощник» дела. Передача выборки записей провайдеру включается отдельно для каждого запроса; история чата также передаётся провайдеру. Результаты модели требуют проверки человеком. Предложения Graph Agent можно добавить в дело отдельным действием после проверки; новые записи получают статус «Не проверено». Подробности — в [документации API](docs/api.md).

## Windows

Нужны Python 3.14 и Node.js 24 с npm. Из корня репозитория выполните

```powershell
./scripts/setup.ps1
./scripts/start.ps1
```

Откройте адрес интерфейса, который выведет start.ps1. По умолчанию это http://127.0.0.1:5174. API доступен на http://127.0.0.1:18000/docs. Если порт занят, запустите `./scripts/start.ps1 -BackendPort 18001`. Журналы backend находятся в `data/logs`. Для остановки нажмите Ctrl+C.

Настройки можно задать в корневом `.env` по образцу `.env.example`. По умолчанию база создаётся в `data/oracle.db`. Секреты и данные не добавляйте в Git.

## Linux

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r apps/backend/requirements.lock
(cd apps/frontend && npm ci)
(cd apps/backend && ../../.venv/bin/python -m alembic upgrade head)
(cd apps/backend && ../../.venv/bin/python -m uvicorn oracle_app.main:app --host 127.0.0.1 --port 8000)
```

В другом терминале запустите `cd apps/frontend && npm run dev`.

## Docker

`docker compose up --build` запускает локальные сервисы. Данные базы хранятся в именованном томе. Для остановки используйте `docker compose down`.

## Проверки и документация

Команды приведены в [docs/testing.md](docs/testing.md). Архитектура описана в [docs/architecture.md](docs/architecture.md), текущий статус — в [docs/progress.md](docs/progress.md).


Порты запуска можно задать параметрами -BackendPort 18001 -FrontendPort 5175. Журналы backend находятся в data/logs.

Если порты заняты, start.ps1 автоматически выберет следующие свободные и покажет адреса. Журналы запуска находятся в data/logs/backend-error-<PID>.log и backend-output-<PID>.log.
