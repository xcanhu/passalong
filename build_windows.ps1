$ErrorActionPreference = 'Stop'

Push-Location -LiteralPath $PSScriptRoot
try {
    $icon = Join-Path $PSScriptRoot 'feedback_relay/assets/feedback_relay.ico'
    $webRoot = Join-Path $PSScriptRoot 'feedback_relay/web'
    $sample = Join-Path $PSScriptRoot 'feedback_relay/assets/demo-chart.png'
    $python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { 'python' }
    & $python -m PyInstaller --noconfirm --onefile --windowed --name PassAlong `
        --distpath dist --specpath build --workpath build/pyinstaller `
        --icon $icon `
        --add-data "${icon}:feedback_relay/assets" `
        --add-data "${webRoot}:feedback_relay/web" `
        --add-data "${sample}:feedback_relay/assets" `
        windows_app.pyw
    if ($LASTEXITCODE -ne 0) {
        throw "Windows build failed with exit code $LASTEXITCODE."
    }
    Copy-Item -LiteralPath LICENSE -Destination dist/LICENSE.txt
}
finally {
    Pop-Location
}
