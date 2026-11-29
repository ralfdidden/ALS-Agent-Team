@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

cd /d "%~dp0"

echo ========================================================================
echo   ALS-Agent-Team (Central) - Running UC1, UC2, UC3 + Web Presentation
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

echo [1/4] UC1: Probable causes of ALS ^(central\agents\uc1_als_causes^)...
"%VENV_PYTHON%" central\agents\uc1_als_causes\main.py --output central\output\uc1_als_causes.json
if errorlevel 1 (
    echo [ERROR] UC1 ^(uc1_als_causes^) failed.
    goto :error
)
echo.

echo [2/4] UC2: Documented ALS reversals ^& case reports ^(central\agents\uc2_als_reversals^)...
"%VENV_PYTHON%" central\agents\uc2_als_reversals\main.py
if errorlevel 1 (
    echo [ERROR] UC2 ^(uc2_als_reversals^) failed.
    goto :error
)
echo.

echo [3/4] UC3: Correlation analysis - causes vs. reversals ^(central\agents\uc3_correlation_analysis^)...
"%VENV_PYTHON%" central\agents\uc3_correlation_analysis\main.py
if errorlevel 1 (
    echo [ERROR] UC3 ^(uc3_correlation_analysis^) failed.
    goto :error
)
echo.

echo [4/4] Presentation: Generating HTML web overview ^(central\agents\web_presentation^)...
"%VENV_PYTHON%" central\agents\web_presentation\main.py
if errorlevel 1 (
    echo [ERROR] Web Presentation ^(web_presentation^) failed.
    goto :error
)
echo.

echo ========================================================================
echo   Done! All central output files have been freshly generated:
echo     - central\output\uc1_als_causes.json
echo     - central\output\uc2_als_reversals.json
echo     - central\output\uc2_als_reversals.md
echo     - central\output\uc3_correlation_analysis.json
echo     - central\output\uc3_correlation_analysis.md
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
