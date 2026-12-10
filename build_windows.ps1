param([string]$DistPath = 'dist')

$ErrorActionPreference = 'Stop'

Push-Location -LiteralPath $PSScriptRoot
$originalPath = $env:Path
try {
    $icon = Join-Path $PSScriptRoot 'feedback_relay/assets/feedback_relay.ico'
    $webRoot = Join-Path $PSScriptRoot 'feedback_relay/web'
    $sample = Join-Path $PSScriptRoot 'feedback_relay/assets/demo-chart.png'
    $python = if (Test-Path '.venv/Scripts/python.exe') {
        (Resolve-Path '.venv/Scripts/python.exe').Path
    } else {
        (Get-Command python -CommandType Application | Select-Object -First 1).Source
    }
    $pythonBase = & $python -c "import sys, sysconfig; assert sysconfig.get_platform() == 'win-amd64', 'Use 64-bit Windows Python'; print(sys.base_prefix)"
    if ($LASTEXITCODE -ne 0) { throw 'A Windows x64 Python interpreter is required.' }
    # Resolve bundled libraries from Python and Windows, never from unrelated desktop tools.
    $env:Path = @((Split-Path $python), $pythonBase, (Join-Path $pythonBase 'DLLs'),
                  [Environment]::SystemDirectory, $env:SystemRoot) -join ';'
    & $python -m PyInstaller --noconfirm --onefile --windowed --noupx --name PassAlong `
        --distpath $DistPath --specpath build --workpath build/windows-x64 `
        --icon $icon `
        --add-data "${icon}:feedback_relay/assets" `
        --add-data "${webRoot}:feedback_relay/web" `
        --add-data "${sample}:feedback_relay/assets" `
        windows_app.pyw
    if ($LASTEXITCODE -ne 0) {
        throw "Windows build failed with exit code $LASTEXITCODE."
    }
    & $python scripts/package_windows.py $DistPath
    if ($LASTEXITCODE -ne 0) { throw 'Failed to package the executable and its licenses.' }
}
finally {
    $env:Path = $originalPath
    Pop-Location
}
