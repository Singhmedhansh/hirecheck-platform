# Starts the API, the background worker and the web app, each in its own window. Windows PowerShell.
# Native tools write normal progress to stderr; Windows PowerShell 5.1 would show that as red errors under "Stop".
# Every native call below checks $LASTEXITCODE explicitly instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$venvPy = "$Root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { Write-Host "Run .\scripts\setup.ps1 first." -ForegroundColor Red; exit 1 }
New-Item -ItemType Directory -Force "$Root\logs" | Out-Null

# Bring the database up to date (safe every time). Output is shown only if it fails.
Push-Location "$Root\backend"
$out = & $venvPy -m alembic upgrade head 2>&1
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) {
  $out | ForEach-Object { Write-Host "$_" }
  Write-Host "The database migration failed. Run .\scripts\setup.ps1 and read the message above." -ForegroundColor Red
  exit 1
}

# Each window shows live output and also writes it to logs\. ForEach-Object ToString() turns stderr lines into plain text.
$tee = 'ForEach-Object { $_.ToString() } | Tee-Object -FilePath'
$api = "Set-Location '$Root\backend'; & '$venvPy' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 2>&1 | $tee '$Root\logs\api.log'"
$wrk = "Set-Location '$Root\backend'; & '$venvPy' -m app.worker 2>&1 | $tee '$Root\logs\worker.log'"
$web = "Set-Location '$Root\frontend'; npm run dev -- --hostname 127.0.0.1 --port 3000 2>&1 | $tee '$Root\logs\web.log'"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $api
Start-Process powershell -ArgumentList "-NoExit", "-Command", $wrk
Start-Process powershell -ArgumentList "-NoExit", "-Command", $web

Write-Host ""
Write-Host "HireCheck is starting in three windows." -ForegroundColor Green
Write-Host "  Web app   http://127.0.0.1:3000   (the first page load compiles and can take a few seconds)"
Write-Host "  API docs  http://127.0.0.1:8000/docs"
Write-Host "  Logs      $Root\logs"
Write-Host "Close the three windows to stop."
