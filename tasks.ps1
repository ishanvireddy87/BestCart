# Windows-native task runner. Usage: .\tasks.ps1 <setup|lint|fmt|test|check>
param(
    [Parameter(Position = 0)]
    [ValidateSet("setup", "lint", "fmt", "test", "check")]
    [string]$Task = "check"
)

$ErrorActionPreference = "Stop"

# Keep Python and the console on UTF-8 so the rupee sign prints correctly, even when piped.
$env:PYTHONUTF8 = "1"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

function Invoke-Step([string]$Cmd) {
    Write-Host ">> $Cmd" -ForegroundColor Cyan
    Invoke-Expression $Cmd
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

switch ($Task) {
    "setup" {
        if (-not (Test-Path .venv)) { Invoke-Step "py -3.11 -m venv .venv" }
        Invoke-Step ".\.venv\Scripts\python -m pip install --upgrade pip"
        Invoke-Step ".\.venv\Scripts\python -m pip install -e '.[dev]'"
        if (Test-Path .git) { Invoke-Step ".\.venv\Scripts\pre-commit install" }
        if (-not (Test-Path .env)) { Copy-Item .env.example .env }
    }
    "lint"  { Invoke-Step "ruff check ."; Invoke-Step "ruff format --check ." }
    "fmt"   { Invoke-Step "ruff check --fix ."; Invoke-Step "ruff format ." }
    "test"  { Invoke-Step "pytest --cov" }
    "check" { & $PSCommandPath lint; & $PSCommandPath test }
}
