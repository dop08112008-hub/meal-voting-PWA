$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$ApiDir = Join-Path $Root "apps\api"
$PwaDir = Join-Path $Root "apps\pwa"
$UvicornExe = Join-Path $ApiDir ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $UvicornExe)) {
    Write-Error "Chua thay virtualenv tai $UvicornExe. Hay chay setup trong README.md truoc."
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " Khoi dong Hom Nay An Gi? (Localhost)" -ForegroundColor Cyan
Write-Host " Frontend : http://localhost:5173" -ForegroundColor Green
Write-Host " Backend  : http://localhost:8000/docs" -ForegroundColor Green
Write-Host " PIN      : 1234" -ForegroundColor Yellow
Write-Host "==========================================" -ForegroundColor Cyan

$apiProc = Start-Process -FilePath $UvicornExe `
    -ArgumentList "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000" `
    -WorkingDirectory $ApiDir `
    -PassThru

try {
    Push-Location $PwaDir
    npm run dev
} finally {
    Pop-Location -ErrorAction SilentlyContinue
    if ($apiProc -and -not $apiProc.HasExited) {
        Stop-Process -Id $apiProc.Id -Force -ErrorAction SilentlyContinue
    }
}
