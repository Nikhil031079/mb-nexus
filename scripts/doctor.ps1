<#
.SYNOPSIS
    Verify the MB Nexus development environment.
.DESCRIPTION
    Checks that Python, Git, Docker, and required files are present and configured.
#>

$ErrorActionPreference = "SilentlyContinue"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Passed = 0
$Failed = 0

Write-Host ""
Write-Host "====================================="
Write-Host "    MB Nexus Doctor"
Write-Host "====================================="
Write-Host ""

function Test-Check {
    param([string]$Name, [scriptblock]$Check)
    $result = & $Check
    if ($result) {
        Write-Host "  [PASS] $Name" -ForegroundColor Green
        $script:Passed++
    } else {
        Write-Host "  [FAIL] $Name" -ForegroundColor Red
        $script:Failed++
    }
}

Write-Host "Checking tools..."
Test-Check "Python installed" { (python --version 2>&1) -match "Python 3\.(1[1-9]|[2-9])" }
Test-Check "pip installed" { (pip --version 2>&1) -match "pip" }
Test-Check "Git installed" { (git --version 2>&1) -match "git version" }
Test-Check "Docker installed" { (docker --version 2>&1) -match "Docker version" }

Write-Host ""
Write-Host "Checking project structure..."
Test-Check "pyproject.toml exists" { Test-Path (Join-Path $RootDir "apps\api\pyproject.toml") }
Test-Check "requirements.txt exists" { Test-Path (Join-Path $RootDir "apps\api\requirements.txt") }
Test-Check "requirements-dev.txt exists" { Test-Path (Join-Path $RootDir "apps\api\requirements-dev.txt") }
Test-Check ".gitignore exists" { Test-Path (Join-Path $RootDir ".gitignore") }
Test-Check ".env exists" { Test-Path (Join-Path $RootDir ".env") }
Test-Check "Dockerfile exists" { Test-Path (Join-Path $RootDir "docker\Dockerfile.api") }
Test-Check "docker-compose.yml exists" { Test-Path (Join-Path $RootDir "docker\docker-compose.yml") }
Test-Check "tests/ has test files" { (Get-ChildItem (Join-Path $RootDir "tests\test_*.py") -ErrorAction SilentlyContinue).Count -gt 0 }

Write-Host ""
Write-Host "Checking virtual environment..."
$VenvDir = Join-Path $RootDir "apps\api\.venv"
Test-Check "Virtual environment exists" { Test-Path $VenvDir }

Write-Host ""
Write-Host "====================================="
Write-Host "    Results: $Passed passed, $Failed failed"
Write-Host "====================================="
Write-Host ""

if ($Failed -gt 0) {
    Write-Host "Some checks failed. Run .\bootstrap.ps1 to fix." -ForegroundColor Yellow
    exit 1
} else {
    Write-Host "All checks passed!" -ForegroundColor Green
}
