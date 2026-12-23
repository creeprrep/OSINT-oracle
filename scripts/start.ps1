param(
    [ValidateRange(1024, 65535)][int]$BackendPort = 18000,
    [ValidateRange(1024, 65535)][int]$FrontendPort = 5174
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Сначала выполните scripts/setup.ps1' }

function Find-AvailableOraclePort {
    param([int]$PreferredPort, [int[]]$ExcludedPorts = @())

    for ($port = $PreferredPort; $port -le [Math]::Min(65535, $PreferredPort + 100); $port++) {
        if ($ExcludedPorts -contains $port) { continue }
        $listener = New-Object System.Net.Sockets.TcpListener ([System.Net.IPAddress]::Loopback, $port)
        try {
            $listener.ExclusiveAddressUse = $true
            $listener.Start()
            return $port
        } catch [System.Net.Sockets.SocketException] {
            continue
        } finally {
            $listener.Stop()
        }
    }
    throw "Не удалось найти свободный порт начиная с $PreferredPort."
}

$requestedBackend = $BackendPort
$requestedFrontend = $FrontendPort
$BackendPort = Find-AvailableOraclePort -PreferredPort $BackendPort
$FrontendPort = Find-AvailableOraclePort -PreferredPort $FrontendPort -ExcludedPorts @($BackendPort)
if ($BackendPort -ne $requestedBackend) { Write-Host "Порт $requestedBackend занят. Backend использует $BackendPort." }
if ($FrontendPort -ne $requestedFrontend) { Write-Host "Порт $requestedFrontend занят. Frontend использует $FrontendPort." }

$backend = Join-Path $root 'apps/backend'
$frontend = Join-Path $root 'apps/frontend'
Push-Location $backend
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось применить миграции' }
} finally { Pop-Location }

$logDirectory = Join-Path $root 'data/logs'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$backendErrorLog = Join-Path $logDirectory "backend-error-$PID.log"
$backendOutputLog = Join-Path $logDirectory "backend-output-$PID.log"
$previousOrigins = $env:ORACLE_ALLOWED_ORIGINS
$previousTarget = $env:ORACLE_API_TARGET
$server = $null
try {
    $origins = @("http://127.0.0.1:$FrontendPort", "http://localhost:$FrontendPort")
    if ($previousOrigins) { $origins += @($previousOrigins | ConvertFrom-Json) }
    $env:ORACLE_ALLOWED_ORIGINS = ConvertTo-Json -InputObject @($origins | Select-Object -Unique) -Compress
    $env:ORACLE_API_TARGET = "http://127.0.0.1:$BackendPort"
    $server = Start-Process -FilePath $python -ArgumentList '-m', 'uvicorn', 'oracle_app.main:app', '--host', '127.0.0.1', '--port', "$BackendPort" -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardError $backendErrorLog -RedirectStandardOutput $backendOutputLog -PassThru
    $ready = $false
    for ($attempt = 0; $attempt -lt 50; $attempt++) {
        if ($server.HasExited) {
            $details = Get-Content -LiteralPath $backendErrorLog -Tail 20 -ErrorAction SilentlyContinue
            throw "Backend завершился. Журнал: $backendErrorLog`n$($details -join "`n")"
        }
        try {
            $response = Invoke-RestMethod "http://127.0.0.1:$BackendPort/api/v1/ready" -TimeoutSec 1
            if ($response.status -eq 'ready' -and -not $server.HasExited) { $ready = $true; break }
        } catch {
            # Сервер может ещё запускаться.
        }
        Start-Sleep -Milliseconds 200
    }
    if (-not $ready) { throw "Backend не подтвердил готовность. Журнал: $backendErrorLog" }
    Write-Host "Backend: http://127.0.0.1:$BackendPort"
    Write-Host "Интерфейс: http://127.0.0.1:$FrontendPort"
    Push-Location $frontend
    try {
        npm.cmd run dev -- --port $FrontendPort --bypass-lock
        if ($LASTEXITCODE -ne 0) { throw "Frontend завершился. Проверьте порт $FrontendPort." }
    } finally { Pop-Location }
} finally {
    $env:ORACLE_API_TARGET = $previousTarget
    $env:ORACLE_ALLOWED_ORIGINS = $previousOrigins
    if ($null -ne $server -and -not $server.HasExited) { Stop-Process -Id $server.Id }
}
