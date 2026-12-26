# Checks ForeAI on this computer and writes a report (check-report.txt in the repo folder).
# Run from the repo:  powershell -ExecutionPolicy Bypass -File scripts\check-foreai.ps1
# Needs: Go, Node.js, Ollama with the model below, and the Wails CLI if ForeAI.exe isn't built yet.

param(
    [string]$ShotDir = "$env:USERPROFILE\AppData\LocalLow\UNEEKOR\VIEW\ShotData",
    [string]$Model = "qwen3:8b",
    [int]$Port = 8765
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$report = Join-Path $root "check-report.txt"
Set-Content -Path $report -Value "ForeAI check  $(Get-Date -Format s)" -Encoding utf8

function Log([string]$text) {
    Write-Output $text
    Add-Content -Path $report -Value $text -Encoding utf8
}

function Section([string]$title) { Log ""; Log "== $title ==" }

# 1. Tests
Section "Desktop (Go) tests"
if (Get-Command go -ErrorAction SilentlyContinue) {
    Push-Location (Join-Path $root "desktop")
    $goOut = (go test ./... 2>&1 | Out-String).Trim()
    Log $goOut
    Pop-Location
} else { Log "Go not installed; skipping desktop tests." }

Section "Frontend tests"
Push-Location (Join-Path $root "frontend")
if (Test-Path "node_modules") {
    Log (((npm test 2>&1 | Out-String) -split "`n" | Where-Object { $_ -match "Tests |FAIL" }) -join "`n")
} else { Log "node_modules missing; run npm install in frontend first." }
Pop-Location

# 2. Ollama
Section "Ollama"
try {
    $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 5
    $names = $tags.models | ForEach-Object { $_.name }
    Log "Reachable. Models: $($names -join ', ')"
    if ($names -notcontains $Model) { Log "WARNING: $Model is not installed (ollama pull $Model)." }
} catch { Log "Ollama not reachable at 127.0.0.1:11434: $($_.Exception.Message)" }

# 3. Uneekor shot files: what fields does VIEW write?
Section "Uneekor shot folder"
if (Test-Path $ShotDir) {
    $folders = Get-ChildItem -Path $ShotDir -Directory | Where-Object { $_.Name -match '^\d+$' } |
        Sort-Object { [int]$_.Name } -Descending
    Log "Shot folders: $($folders.Count) in $ShotDir"
    $keysSeen = @{}
    foreach ($folder in ($folders | Select-Object -First 5)) {
        $file = Join-Path $folder.FullName "shotinfo_ai.json"
        if (-not (Test-Path $file)) { continue }
        try {
            $info = Get-Content $file -Raw | ConvertFrom-Json
            foreach ($key in $info.data.PSObject.Properties.Name) { $keysSeen[$key] = $true }
        } catch { Log "Could not read $file" }
    }
    Log "Data fields in the 5 newest shots: $(($keysSeen.Keys | Sort-Object) -join ', ')"
    $impactLike = $keysSeen.Keys | Where-Object { $_ -match 'impact|vertical|horizontal|face|loft|side|lie' }
    if ($impactLike) { Log "Fields that may describe strike or face: $($impactLike -join ', ')" }
    else { Log "No impact, face, or lie fields found in these shots." }
} else { Log "Shot folder not found: $ShotDir" }

# 4. Start the desktop app headless (HTTP mode) and send a test shot
Section "Test shot through the coach"
$base = "http://127.0.0.1:$Port"
$exe = Join-Path $root "desktop\build\bin\ForeAI.exe"
if (-not (Test-Path $exe)) {
    if (Get-Command wails -ErrorAction SilentlyContinue) {
        Push-Location (Join-Path $root "desktop")
        wails build | Out-Null
        Pop-Location
    }
}
function Test-App { try { Invoke-RestMethod -Uri "$base/api/status" -TimeoutSec 3 | Out-Null; return $true } catch { return $false } }
$started = $null
if (-not (Test-App) -and (Test-Path $exe)) {
    $env:FOREAI_HTTP = "127.0.0.1:$Port"
    $started = Start-Process -FilePath $exe -PassThru -WindowStyle Hidden
    $env:FOREAI_HTTP = $null
    for ($i = 0; $i -lt 30 -and -not (Test-App); $i++) { Start-Sleep -Seconds 1 }
}
if (-not (Test-App)) {
    Log "ForeAI did not start on port $Port. Build it first (wails build in desktop) or check the exe path: $exe"
} else {
    $body = @{
        shot   = @{ ball_speed = 147.5; launch_angle = 14.3; spin_rate = 3250; spin_axis = -3.2; club_speed = 99.2; carry_distance = 242 }
        impact = @{ vertical_mm = 2; horizontal_mm = -3 }
        model  = $Model
        club   = "Driver"
    } | ConvertTo-Json -Depth 5
    try {
        $sent = Invoke-RestMethod -Uri "$base/api/analyze" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 10
        Log "Sent test shot: $($sent.id) status $($sent.status)"
        $record = $null
        for ($i = 0; $i -lt 120; $i++) {
            Start-Sleep -Seconds 2
            $shots = (Invoke-RestMethod -Uri "$base/api/shots" -TimeoutSec 10).shots
            $record = $shots | Where-Object { $_.id -eq $sent.id }
            if ($record -and $record.status -ne "analyzing") { break }
        }
        if ($record) {
            Log "Status: $($record.status)"
            if ($record.analysis) {
                Log "Fault: $($record.analysis.fault)"
                Log "Cause: $($record.analysis.cause)"
                Log "Fix ($($record.analysis.fix_type)): $($record.analysis.fix)"
                Log "Good range: $($record.analysis.good_range)"
            }
            if ($record.error) { Log "Error: $($record.error)" }
            if ($record.impact) { Log "Impact shown: $($record.impact.vertical_mm) mm vertical, $($record.impact.horizontal_mm) mm horizontal" }
            if ($record.estimates) { Log "Estimated spin loft $([math]::Round($record.estimates.spin_loft,1)), face to path $([math]::Round($record.estimates.face_to_path,1))" }
        } else { Log "Test shot not found in the recent list." }
    } catch { Log "Test shot failed: $($_.Exception.Message)" }
}
if ($started) { Stop-Process -Id $started.Id -Force -ErrorAction SilentlyContinue }

Section "Done"
Log "Report saved to $report"
