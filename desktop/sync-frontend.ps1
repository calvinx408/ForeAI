# Copies the built React app (../static) into the Go project so it can be embedded in the desktop app.
# Run `npm run build` in ../frontend first.
$ErrorActionPreference = "Stop"
$source = Join-Path $PSScriptRoot "..\static"
$target = Join-Path $PSScriptRoot "frontend\dist"
if (Test-Path $target) { Remove-Item -Recurse -Force $target }
New-Item -ItemType Directory -Force -Path $target | Out-Null
Copy-Item -Recurse -Force (Join-Path $source "*") $target
Write-Output "Copied React build to $target"
