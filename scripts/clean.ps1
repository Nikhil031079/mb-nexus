<#
.SYNOPSIS
    Clean build artifacts and caches from MB Nexus.
.DESCRIPTION
    Removes __pycache__, .pytest_cache, .ruff_cache, build artifacts, and temp files.
#>

$ErrorActionPreference = "SilentlyContinue"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host ""
Write-Host "====================================="
Write-Host "    MB Nexus Clean"
Write-Host "====================================="
Write-Host ""

$Removed = 0

# Remove Python caches
Write-Host "Removing Python caches..."
$caches = Get-ChildItem -Path $RootDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue
foreach ($cache in $caches) {
    Remove-Item -Recurse -Force $cache.FullName
    Write-Host "  Removed: $($cache.FullName)"
    $Removed++
}

# Remove pytest cache
Write-Host "Removing test caches..."
$pytestCaches = Get-ChildItem -Path $RootDir -Recurse -Directory -Filter ".pytest_cache" -ErrorAction SilentlyContinue
foreach ($cache in $pytestCaches) {
    Remove-Item -Recurse -Force $cache.FullName
    Write-Host "  Removed: $($cache.FullName)"
    $Removed++
}

# Remove ruff cache
Write-Host "Removing linter caches..."
$ruffCaches = Get-ChildItem -Path $RootDir -Recurse -Directory -Filter ".ruff_cache" -ErrorAction SilentlyContinue
foreach ($cache in $ruffCaches) {
    Remove-Item -Recurse -Force $cache.FullName
    Write-Host "  Removed: $($cache.FullName)"
    $Removed++
}

# Remove .pyc files
Write-Host "Removing .pyc files..."
$pycFiles = Get-ChildItem -Path $RootDir -Recurse -File -Filter "*.pyc" -ErrorAction SilentlyContinue
foreach ($file in $pycFiles) {
    Remove-Item -Force $file.FullName
    Write-Host "  Removed: $($file.FullName)"
    $Removed++
}

# Remove build artifacts
Write-Host "Removing build artifacts..."
$buildDirs = @("dist", "build", "*.egg-info")
foreach ($pattern in $buildDirs) {
    $items = Get-ChildItem -Path $RootDir -Recurse -Directory -Filter $pattern -ErrorAction SilentlyContinue
    foreach ($item in $items) {
        Remove-Item -Recurse -Force $item.FullName
        Write-Host "  Removed: $($item.FullName)"
        $Removed++
    }
}

# Remove coverage files
Write-Host "Removing coverage files..."
$coverageFiles = Get-ChildItem -Path $RootDir -Recurse -File -Filter ".coverage" -ErrorAction SilentlyContinue
foreach ($file in $coverageFiles) {
    Remove-Item -Force $file.FullName
    Write-Host "  Removed: $($file.FullName)"
    $Removed++
}

$htmlcov = Join-Path $RootDir "htmlcov"
if (Test-Path $htmlcov) {
    Remove-Item -Recurse -Force $htmlcov
    Write-Host "  Removed: $htmlcov"
    $Removed++
}

Write-Host ""
Write-Host "====================================="
Write-Host "    Cleaned $Removed items."
Write-Host "====================================="
Write-Host ""
