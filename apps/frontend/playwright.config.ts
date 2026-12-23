import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://127.0.0.1:25173' },
  webServer: [
    {
      command:
        'python -m alembic upgrade head && python -m uvicorn oracle_app.main:app --host 127.0.0.1 --port 28000',
      cwd: '../backend',
      url: 'http://127.0.0.1:28000/api/v1/health',
      env: {
        ORACLE_DATABASE_URL: 'sqlite+aiosqlite:///./e2e-test.db',
        ORACLE_ALLOWED_ORIGINS:
          '["http://127.0.0.1:25173","http://localhost:25173"]',
      },
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --port 25173 --bypass-lock',
      url: 'http://127.0.0.1:25173',
      env: { ORACLE_API_TARGET: 'http://127.0.0.1:28000' },
      reuseExistingServer: false,
    },
  ],
})
