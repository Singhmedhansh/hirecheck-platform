# HireCheck setup for Windows (PowerShell). Safe to run again.
# Native tools (alembic, pip, npm) write progress to stderr; Windows PowerShell 5.1 would treat that as fatal under "Stop".
# Every native call below checks $LASTEXITCODE explicitly instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Fail($msg) { Write-Host "`nSetup stopped: $msg" -ForegroundColor Red; exit 1 }

# ---- Python 3.12+
$py = $null
foreach ($cand in @(@("py", "-3.13"), @("py", "-3.12"), @("python"))) {
  try {
    $v = & $cand[0] $cand[1..($cand.Length - 1)] -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -eq 0 -and [version]$v -ge [version]"3.12") { $py = $cand; break }
  } catch { }
}
if (-not $py) { Fail "Python 3.12 or newer was not found. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this script again." }

# ---- Node
try { $nv = (node --version).TrimStart("v"); if ([version]($nv.Split(".")[0..1] -join ".") -lt [version]"20.9") { Fail "Node.js 20.9 or newer is required (found $nv). Install the LTS from https://nodejs.org/" } }
catch { Fail "Node.js was not found. Install the LTS version from https://nodejs.org/, then run this script again." }

# ---- backend
Write-Host "==> Creating the Python environment" -ForegroundColor Cyan
Set-Location "$Root\backend"
if (-not (Test-Path ".venv")) { & $py[0] $py[1..($py.Length - 1)] -m venv .venv; if ($LASTEXITCODE -ne 0) { Fail "Creating the Python environment failed." } }
$venvPy = "$Root\backend\.venv\Scripts\python.exe"
$null = & $venvPy -m pip install --quiet --upgrade pip 2>&1
& $venvPy -m pip install --quiet -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "Installing the Python packages failed. Read the message above." }

# ---- .env (with a generated encryption key)
Set-Location $Root
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  $key = & $venvPy -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  $secret = & $venvPy -c "import secrets; print(secrets.token_urlsafe(48))"
  (Get-Content ".env") -replace "^APP_ENCRYPTION_KEY=.*$", "APP_ENCRYPTION_KEY=$key" -replace "^APP_SECRET_KEY=.*$", "APP_SECRET_KEY=$secret" | Set-Content ".env" -Encoding utf8
  Write-Host "Created .env with a fresh encryption key. Add AI/search keys there later (all optional)." -ForegroundColor Green
}

# ---- database
Write-Host "==> Creating the database" -ForegroundColor Cyan
Set-Location "$Root\backend"
$out = & $venvPy -m alembic upgrade head 2>&1
if ($LASTEXITCODE -ne 0) { $out | ForEach-Object { Write-Host $_ }; Fail "The database migration failed. Read the message above." }

# ---- frontend
Write-Host "==> Installing the web app" -ForegroundColor Cyan
Set-Location "$Root\frontend"
npm install --no-audit --no-fund
if ($LASTEXITCODE -ne 0) { Fail "npm install failed. Read the message above." }

Set-Location $Root
Write-Host "`nSetup complete. Start everything with:  .\scripts\start-dev.ps1" -ForegroundColor Green
