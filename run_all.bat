@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

cd /d "%~dp0"

echo ========================================================================
echo   ALS-Agent-Team (Central) - Running ALS Causes, Reversals, Correlation + Web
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

echo [1/4] ALS Causes: Probable causes of ALS ^(central\agents\als_causes^)...
"%VENV_PYTHON%" central\agents\als_causes\main.py --output central\output\als_causes.json
if errorlevel 1 (
    echo [ERROR] ALS Causes ^(als_causes^) failed.
    goto :error
)
echo.

echo [2/4] ALS Reversals: Documented ALS reversals ^& case reports ^(central\agents\als_reversals^)...
"%VENV_PYTHON%" central\agents\als_reversals\main.py
if errorlevel 1 (
    echo [ERROR] ALS Reversals ^(als_reversals^) failed.
    goto :error
)
echo.

echo [3/4] Correlation Analysis: Causes vs. reversals ^(central\agents\correlation_analysis^)...
"%VENV_PYTHON%" central\agents\correlation_analysis\main.py
if errorlevel 1 (
    echo [ERROR] Correlation Analysis ^(correlation_analysis^) failed.
    goto :error
)
echo.

echo [4/4] Web Presentation: Generating HTML web overview ^(central\agents\web_presentation^)...
"%VENV_PYTHON%" central\agents\web_presentation\main.py
if errorlevel 1 (
    echo [ERROR] Web Presentation ^(web_presentation^) failed.
    goto :error
)
echo.

echo ========================================================================
echo   Done! All central output files have been freshly generated:
echo     - central\output\als_causes.json
echo     - central\output\als_reversals.json
echo     - central\output\als_reversals.md
echo     - central\output\correlation_analysis.json
echo     - central\output\correlation_analysis.md
echo     - central\output\als_overview.html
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
