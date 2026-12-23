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

Pytest проверяет доступность API, ограничения Host и Origin, конфигурацию и миграции на временной базе. Vitest проверяет состояния интерфейса и повтор запроса. Playwright проверяет связь браузера с реальным API. CI запускает проверки на Linux.

