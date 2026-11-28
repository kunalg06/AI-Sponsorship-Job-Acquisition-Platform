<#
  Start the local app: FastAPI on 127.0.0.1:8000 and the Next.js UI on 127.0.0.1:3000.
  Run:  .\start.ps1        (or double-click start.bat)
  Stop: press Ctrl+C in this window; both servers are stopped.
#>
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

function Need($cmd, $hint) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "'$cmd' was not found. $hint" }
}
Need "uv" "Install uv from https://docs.astral.sh/uv/ and re-run."
Need "node" "Install Node.js 20 or newer and re-run."
Need "npm" "Install Node.js 20 or newer and re-run."

foreach ($port in 8000, 3000) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Close the other copy of the app (or whatever uses that port) and re-run."
    }
}

# Ollama is optional at startup: the app runs without it and shows a clear message where it is needed.
try {
    $null = Invoke-WebRequest "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 2
    Write-Host "Ollama: running"
} catch {
    Write-Warning "Ollama is not running. The app will start, but extraction, matching and document generation need it. Start Ollama, then retry from the app."
}

Push-Location "$root\frontend"
if (-not (Test-Path "node_modules")) { Write-Host "Installing frontend packages (first run)..."; npm install --no-audit --no-fund; if ($LASTEXITCODE) { throw "npm install failed" } }
$buildId = Get-Item ".next\BUILD_ID" -ErrorAction SilentlyContinue
$newest = Get-ChildItem -Recurse -File src, package.json, next.config.ts | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $buildId -or $newest.LastWriteTime -gt $buildId.LastWriteTime) {
    Write-Host "Building the UI..."
    npm run build
    if ($LASTEXITCODE) { throw "UI build failed" }
}
Pop-Location

Write-Host "Starting the API..."
$api = Start-Process -FilePath "uv" -ArgumentList "run", "python", "-m", "api" -WorkingDirectory $root -PassThru -NoNewWindow
try {
    $up = $false
    for ($i = 0; $i -lt 40 -and -not $up; $i++) {
        Start-Sleep -Milliseconds 500
        if ($api.HasExited) { throw "The API exited during startup (see the messages above)." }
        try { $null = Invoke-WebRequest "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2; $up = $true } catch { }
    }
    if (-not $up) { throw "The API did not become ready within 20 seconds." }
    Write-Host "API ready. Opening http://127.0.0.1:3000  (Ctrl+C to stop)"
    if (-not $env:NO_BROWSER) { Start-Job { Start-Sleep 3; Start-Process "http://127.0.0.1:3000" } | Out-Null }
    Set-Location "$root\frontend"
    npm run start
} finally {
    if ($api -and -not $api.HasExited) { & taskkill /PID $api.Id /T /F | Out-Null }
    Write-Host "Stopped."
}
