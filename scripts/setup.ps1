$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
if (-not (Test-Path '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать виртуальное окружение' }
}
& ./.venv/Scripts/python.exe -m pip install -r apps/backend/requirements.lock
if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить зависимости Python' }
Push-Location apps/frontend
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить зависимости Node.js' }
} finally { Pop-Location }
Push-Location apps/backend
try {
    & ../../.venv/Scripts/python.exe -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось применить миграции' }
} finally { Pop-Location }
