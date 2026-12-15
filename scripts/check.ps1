# Local gate: lint, unit tests, compile/import check, browser smoke. Stops at the first failure.
# Run from anywhere: powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check.ps1
# No type-check step: the repo has no mypy config.
# No production build step: Streamlit has none, hosts run app.py from source. The two "build equivalent" steps
# (byte-compile, then import the app modules) stand in for it, and the smoke runs the server in production-like mode.
Set-Location (Split-Path -Parent $PSScriptRoot)

$python = 'python'
if (Test-Path '.venv\Scripts\python.exe') { $python = '.venv\Scripts\python.exe' }

# The gate never needs a real key. Blank them for this process so nothing can call a paid API.
$saved = @{}
foreach ($name in 'GEMINI_API_KEY', 'GOOGLE_API_KEY') {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    [Environment]::SetEnvironmentVariable($name, $null, 'Process')
}

$importCheck = "import sys; sys.path.insert(0, 'src'); import core.analyzer, core.scraper, core.team_preview, ui.components, ui.pages"
$steps = @(
    @{ Name = 'lint';    Args = @('-m', 'ruff', 'check', '.') },
    @{ Name = 'tests';   Args = @('-m', 'pytest', '-q') },
    @{ Name = 'compile (build equivalent)'; Args = @('-m', 'compileall', '-q', 'app.py', 'src', 'scripts') },
    @{ Name = 'import (build equivalent)'; Args = @('-c', $importCheck) },
    @{ Name = 'smoke';   Args = @('scripts/gate_smoke.py') }
)

$code = 0
try {
    foreach ($step in $steps) {
        Write-Host "== $($step.Name)"
        $global:LASTEXITCODE = 1  # stays 1 if python cannot be started at all
        $timer = [Diagnostics.Stopwatch]::StartNew()
        $stepArgs = $step.Args
        & $python @stepArgs
        $code = $LASTEXITCODE
        $seconds = [math]::Round($timer.Elapsed.TotalSeconds, 1)
        if ($code -ne 0) { Write-Host "FAIL $($step.Name) (exit $code, ${seconds}s)"; break }
        Write-Host "PASS $($step.Name) (${seconds}s)"
    }
} finally {
    foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
}
if ($code -eq 0) { Write-Host 'GATE GREEN' }
exit $code
