@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

cd /d "%~dp0"

echo ========================================================================
echo   ALS-Agent-Team - Running full 4-agent pipeline
echo ========================================================================
echo.

set "VENV_PYTHON=.venv\Scripts\python.exe"

if not exist "%VENV_PYTHON%" (
    echo [Setup] Virtual environment .venv not found. Creating it now...
    if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
        "%LOCALAPPDATA%\Python\bin\python.exe" -m venv .venv
    ) else (
        where py >nul 2>&1
        if not errorlevel 1 (
            py -m venv .venv
        ) else (
            python -m venv .venv
        )
    )
    if errorlevel 1 (
        echo [ERROR] Could not create .venv. Please verify that Python is installed.
        goto :error
    )

    echo [Setup] Installing packages from requirements.txt...
    "%VENV_PYTHON%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install packages from requirements.txt.
        goto :error
    )
    echo.
)

echo [1/4] Agent 1: Suspected causes of ALS ^(agents\als_causes^)...
"%VENV_PYTHON%" agents\als_causes\main.py --output output\als_report.json
if errorlevel 1 (
    echo [ERROR] Agent 1 ^(als_causes^) failed.
    goto :error
)
echo.

echo [2/4] Agent 2: Documented ALS reversals by Dr. Bedlack ^(agents\bedlack_reversals^)...
"%VENV_PYTHON%" agents\bedlack_reversals\main.py
if errorlevel 1 (
    echo [ERROR] Agent 2 ^(bedlack_reversals^) failed.
    goto :error
)
echo.

echo [3/4] Agent 3: Correlation analysis - causes vs. recovery ^(agents\correlation_analysis^)...
"%VENV_PYTHON%" agents\correlation_analysis\main.py
if errorlevel 1 (
    echo [ERROR] Agent 3 ^(correlation_analysis^) failed.
    goto :error
)
echo.

echo [4/4] Agent 4: Generating HTML web presentation ^(agents\web_presentation^)...
"%VENV_PYTHON%" agents\web_presentation\main.py
if errorlevel 1 (
    echo [ERROR] Agent 4 ^(web_presentation^) failed.
    goto :error
)
echo.

echo ========================================================================
echo   Done! All output files have been freshly generated:
echo     - output\als_report.json
echo     - output\bedlack_reversals.json
echo     - output\bedlack_reversals.md
echo     - output\correlation_recovery.json
echo     - output\correlation_recovery.md
echo     - output\als_overview.html
echo ========================================================================
echo.
if /i "%~1" neq "--no-pause" pause
exit /b 0

:error
echo.
echo ========================================================================
echo   Execution stopped due to an error.
echo ========================================================================
echo.
if /i "%~1" neq "--no-pause" pause
exit /b 1
