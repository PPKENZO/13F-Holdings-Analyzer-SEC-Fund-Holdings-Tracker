$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$env:PYTHONPATH = Join-Path $ProjectRoot "src"

$Python = "py"
if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    $Python = "python"
}
if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    throw "Python was not found. Please install Python 3.10 or newer from https://www.python.org/downloads/"
}

Write-Host "Checking Python packages..."
& $Python -c "import pandas, openpyxl, selenium, lxml, html5lib, bs4, numpy, matplotlib, seaborn" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing required Python packages. This can take a few minutes on first run..."
    & $Python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        throw "Package installation failed."
    }
}

Write-Host "Starting full run..."
& $Python -m holdings_analyzer.cli all
if ($LASTEXITCODE -ne 0) {
    throw "Analyzer run failed."
}
