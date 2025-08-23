@echo off
title SayAgain WebUI Launcher

echo ================================================
echo   SayAgain WebUI Starting...
echo ================================================
echo.

if not exist "python_venv\python.exe" (
    echo ERROR: Python virtual environment not found!
    pause
    exit /b 1
)

if not exist "webui.py" (
    echo ERROR: webui.py not found!
    pause
    exit /b 1
)

echo INFO: Using Python: python_venv\python.exe
echo INFO: Target file: webui.py
echo.
echo Starting WebUI service...
echo Access: http://127.0.0.1:7861
echo.
echo -----------------------------------------------
echo.

python_venv\python.exe webui.py

echo.
echo ================================================
echo   WebUI Closed
pause