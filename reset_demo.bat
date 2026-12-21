@echo off
cd /d "%~dp0"
echo ============================================================
echo   MathMentor - Reset Demo Database (mathmentor.db)
echo ============================================================
echo This will erase current student attempts and recreate the
echo clean demo database (demo at 0 stars + sample class history).
echo Make sure app.py is stopped (Ctrl+C) before resetting.
echo.
set /p confirm=Reset mathmentor.db now? (Y/N): 
if /I not "%confirm%"=="Y" (
    echo Cancelled. No changes were made.
    pause
    exit /b 0
)

if exist "mathmentor.db" (
    del /f /q "mathmentor.db"
    if exist "mathmentor.db" (
        echo ERROR: Could not delete mathmentor.db. Stop app.py first and try again.
        pause
        exit /b 1
    )
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import database; database.init_db(seed_demo=True); print('Clean demo database recreated successfully!')"
) else (
    python -c "import database; database.init_db(seed_demo=True); print('Clean demo database recreated successfully!')"
)
echo.
pause
