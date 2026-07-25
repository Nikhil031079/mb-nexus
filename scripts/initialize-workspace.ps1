Write-Host ""
Write-Host "====================================="
Write-Host "     MB Nexus Workspace Initializer"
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
"packages",
"plugins",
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