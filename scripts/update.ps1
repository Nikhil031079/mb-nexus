<#
.SYNOPSIS
    Update MB Nexus dependencies.
.DESCRIPTION
    Updates pip, reinstalls dependencies, and rebuilds the environment if needed.
#>

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ApiDir = Join-Path $RootDir "apps\api"
$VenvDir = Join-Path $ApiDir ".venv"

Write-Host ""
Write-Host "====================================="
Write-Host "    MB Nexus Update"
Write-Host "====================================="
Write-Host ""

# Check if virtual environment exists
if (!(Test-Path $VenvDir)) {
    Write-Host "Virtual environment not found. Run .\bootstrap.ps1 first." -ForegroundColor Red
    exit 1
}

# Activate venv
Write-Host "[1/3] Activating virtual environment..."
& (Join-Path $VenvDir "Scripts\Activate.ps1")

# Update pip
Write-Host "[2/3] Updating pip..."
pip install --upgrade pip --quiet
Write-Host "  pip updated."

# Install/update dependencies
Write-Host "[3/3] Installing dependencies..."
pip install -r (Join-Path $ApiDir "requirements-dev.txt") --upgrade --quiet
Write-Host "  Dependencies updated."

Write-Host ""
Write-Host "====================================="
Write-Host "    Update complete!"
Write-Host "====================================="
Write-Host ""
Write-Host "Installed packages:"
pip list --format=columns 2>&1 | Select-String -Pattern "fastapi|uvicorn|pytest|ruff|httpx"
Write-Host ""
