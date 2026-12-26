@echo off
cd /d "%~dp0"
rem Start the web app and open it in your browser. Keep this file ASCII-only.
rem Pass extra options after this script, e.g.:  start-web.bat --lan
python -c "import yt_dlp" >nul 2>nul
if errorlevel 1 (
    echo First run: installing dependencies, please wait...
    python -m pip install -r "%~dp0requirements.txt"
    if errorlevel 1 (
        echo.
        echo Dependency installation failed. Check your network or Python installation.
        pause
        exit /b 1
    )
)
echo Keep this window open while using the downloader. Close it to stop.
python "%~dp0downloader\server.py" --open %*
pause
