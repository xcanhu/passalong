@echo off
setlocal
cd /d "%~dp0"
if exist "dist\PassAlong.exe" (
    start "" "dist\PassAlong.exe" %*
    exit /b
)
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m passalong %*
    exit /b
)
py -3 -m passalong %*
if errorlevel 1 pause
