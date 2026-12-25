# Проверки

Из apps/backend с активированным виртуальным окружением

```powershell
python -m ruff check .
python -m ruff format --check .
python -m pytest
```

Из apps/frontend

```powershell
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

Для Playwright Python с зависимостями backend должен быть доступен в PATH. Сквозной тест запускает API на 28000 и Vite на 25173, применяет миграции к отдельной базе e2e-test.db. Не занимайте эти порты другими приложениями.

Тесты с работающей моделью по умолчанию пропущены. Для отдельного запуска настройте AI-провайдер через `ORACLE_AI_PROVIDER`, `ORACLE_AI_BASE_URL` и `ORACLE_AI_MODEL`, запустите модель и выполните из `apps/frontend`:

```powershell
$env:ORACLE_LIVE_AI = '1'
npx playwright test e2e/assistant.spec.ts -g 'локальная модель' --workers=1
Remove-Item Env:ORACLE_LIVE_AI
```

Модель может возвращать разные ответы; успешный запуск не подтверждает достоверность всех её выводов. Сквозной тест создаёт и удаляет тестовые дела в отдельной базе.

Pytest проверяет доступность API, ограничения Host и Origin, конфигурацию и миграции на временной базе. Vitest проверяет состояния интерфейса и повтор запроса. Playwright проверяет связь браузера с реальным API. CI запускает проверки на Linux.

