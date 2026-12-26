@echo off
cd /d "%~dp0"
python -c "import yt_dlp, imageio_ffmpeg" >nul 2>nul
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
start "" pythonw "%~dp0media_downloader.py"
