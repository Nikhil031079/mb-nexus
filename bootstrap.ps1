<#
.SYNOPSIS
    Bootstrap the MB Nexus development environment.
.DESCRIPTION
    Creates virtual environment, installs dependencies, and prepares the workspace.
#>

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ApiDir = Join-Path $RootDir "apps\api"
$VenvDir = Join-Path $ApiDir ".venv"

Write-Host ""
Write-Host "====================================="
Write-Host "    MB Nexus Bootstrap"
Write-Host "====================================="
Write-Host ""

# Check Python
Write-Host "[1/4] Checking Python..."
try {
    $pyVersion = python --version 2>&1
    Write-Host "  Found: $pyVersion"
} catch {
    Write-Host "  ERROR: Python not found. Install Python 3.11+ first." -ForegroundColor Red
    exit 1
}

# Create virtual environment
Write-Host "[2/4] Creating virtual environment..."
if (Test-Path $VenvDir) {
    Write-Host "  Virtual environment already exists."
} else {
    python -m venv $VenvDir
    Write-Host "  Created virtual environment at $VenvDir"
}

# Activate and install dependencies
Write-Host "[3/4] Installing dependencies..."
& (Join-Path $VenvDir "Scripts\Activate.ps1")
pip install --upgrade pip --quiet
pip install -r (Join-Path $ApiDir "requirements-dev.txt") --quiet
Write-Host "  Dependencies installed."

# Copy .env if needed
Write-Host "[4/4] Preparing workspace..."
$EnvFile = Join-Path $RootDir ".env"
$EnvExample = Join-Path $RootDir ".env.example"
if (!(Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "  Created .env from .env.example"
} else {
    Write-Host "  .env already exists or .env.example not found."
}

Write-Host ""
Write-Host "====================================="
Write-Host "    Bootstrap complete!"
Write-Host "====================================="
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Activate the venv:  .\apps\api\.venv\Scripts\Activate.ps1"
Write-Host "  2. Run the API:        uvicorn app.main:app --reload --app-dir apps\api"
Write-Host "  3. Run tests:          cd apps\api && pytest ..\..\tests -v"
Write-Host "  4. Run linter:         ruff check app"
Write-Host ""
