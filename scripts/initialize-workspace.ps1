<#
.SYNOPSIS
    Initialize the MB Nexus workspace structure.
.DESCRIPTION
    Creates all required directories and placeholder files for the project.
#>

Write-Host ""
Write-Host "====================================="
Write-Host "    MB Nexus Workspace Initializer"
Write-Host "====================================="
Write-Host ""

$folders = @(
    "context",
    "prompts",
    "prompts/chatgpt",
    "prompts/gemini",
    "prompts/cursor",
    "prompts/claude",
    "prompts/copilot",
    "docs",
    "docs/ENGINEERING_BIBLE",
    "apps",
    "apps/api",
    "apps/api/app",
    "apps/api/app/core",
    "apps/api/app/api",
    "apps/api/app/config",
    "apps/api/app/events",
    "apps/api/app/models",
    "apps/api/app/schemas",
    "apps/api/app/services",
    "apps/api/app/utils",
    "packages",
    "plugins",
    "docker",
    "scripts",
    "tests"
)

foreach ($folder in $folders) {
    if (!(Test-Path $folder)) {
        New-Item -ItemType Directory -Path $folder | Out-Null
        Write-Host "[Created] $folder"
    }
    else {
        Write-Host "[Exists ] $folder"
    }
}

Write-Host ""
Write-Host "Workspace initialized successfully!"
