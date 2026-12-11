@echo off
REM Build AnalyticsRequestSystem.exe with PyInstaller (run in Command Prompt, Windows).
REM Requires Python 3 on PATH.

python -m pip install --upgrade pyinstaller
if errorlevel 1 goto :fail

python -m unittest test_analyticsrequestsystem
if errorlevel 1 goto :fail

python -m PyInstaller --onefile --console --name AnalyticsRequestSystem analyticsrequestsystem.py
if errorlevel 1 goto :fail

echo.
echo Build complete: dist\AnalyticsRequestSystem.exe
echo The data file analytics_requests.json is created next to the .exe on first save.
goto :eof

:fail
echo.
echo Build failed. Check the messages above.
exit /b 1
