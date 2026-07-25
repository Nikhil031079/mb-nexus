<#
.SYNOPSIS
    Run all verification checks for MB Nexus.
.DESCRIPTION
    Runs tests, linting, and verifies project health.
#>

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ApiDir = Join-Path $RootDir "apps\api"
$TestsDir = Join-Path $RootDir "tests"

Write-Host ""
Write-Host "====================================="
Write-Host "    MB Nexus Verify"
Write-Host "====================================="
Write-Host ""

$AllPassed = $true

# Run linting
Write-Host "[1/3] Running lint checks..."
Push-Location $ApiDir
$lintResult = ruff check app 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "  Lint: PASSED" -ForegroundColor Green
} else {
    Write-Host "  Lint: FAILED" -ForegroundColor Red
    Write-Host $lintResult
    $AllPassed = $false
}
Pop-Location

# Run tests
Write-Host "[2/3] Running tests..."
Push-Location $ApiDir
$testResult = python -m pytest $TestsDir -v --tb=short 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "  Tests: PASSED" -ForegroundColor Green
} else {
    Write-Host "  Tests: FAILED" -ForegroundColor Red
    Write-Host $testResult
    $AllPassed = $false
}
Pop-Location

# Check API starts
Write-Host "[3/3] Checking API startup..."
$job = Start-Job -ScriptBlock {
    param($apiDir)
    Set-Location $apiDir
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8099
} -ArgumentList $ApiDir

Start-Sleep -Seconds 3
try {
    $response = Invoke-WebRequest -Uri "http://127.0.0.1:8099/health" -TimeoutSec 5 -ErrorAction Stop
    if ($response.StatusCode -eq 200) {
        Write-Host "  API startup: PASSED" -ForegroundColor Green
    } else {
        Write-Host "  API startup: FAILED (status $($response.StatusCode))" -ForegroundColor Red
        $AllPassed = $false
    }
} catch {
    Write-Host "  API startup: FAILED" -ForegroundColor Red
    $AllPassed = $false
} finally {
    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force -ErrorAction SilentlyContinue
}

Write-Host ""
if ($AllPassed) {
    Write-Host "====================================="
    Write-Host "    All verifications passed!"
    Write-Host "=====================================" -ForegroundColor Green
} else {
    Write-Host "====================================="
    Write-Host "    Some verifications failed."
    Write-Host "=====================================" -ForegroundColor Red
    exit 1
}
