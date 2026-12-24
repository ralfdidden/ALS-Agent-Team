@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

cd /d "%~dp0"

echo ========================================================================
echo   ALS-Agent-Team (Central) - Running 5-Agent Pipeline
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

echo [1/5] ALS Causes: Probable causes of ALS ^(central\agents\als_causes^)...
"%VENV_PYTHON%" central\agents\als_causes\main.py --output central\output\als_causes.json
if errorlevel 1 (
    echo [ERROR] ALS Causes ^(als_causes^) failed.
    goto :error
)
echo.

echo [2/5] ALS Reversals: HealingALS individual directory ^(central\agents\als_reversals^)...
"%VENV_PYTHON%" central\agents\als_reversals\main.py
if errorlevel 1 (
    echo [ERROR] ALS Reversals ^(als_reversals^) failed.
    goto :error
)
echo.

echo [3/5] Promising Treatments: Dr. Bedlack / ST.A.R. / R.O.A.R. / ClinicalTrials ^(central\agents\promising_treatments^)...
"%VENV_PYTHON%" central\agents\promising_treatments\main.py
if errorlevel 1 (
    echo [ERROR] Promising Treatments ^(promising_treatments^) failed.
    goto :error
)
echo.

echo [4/6] Correlation Analysis: 3-source correlation ^(central\agents\correlation_analysis^)...
"%VENV_PYTHON%" central\agents\correlation_analysis\main.py
if errorlevel 1 (
    echo [ERROR] Correlation Analysis ^(correlation_analysis^) failed.
    goto :error
)
echo.

echo [5/6] Practical Suggestions: 5 plain-language pointers ^(central\agents\practical_suggestions^)...
"%VENV_PYTHON%" central\agents\practical_suggestions\main.py
if errorlevel 1 (
    echo [ERROR] Practical Suggestions ^(practical_suggestions^) failed.
    goto :error
)
echo.

echo [6/6] Web Presentation: Generating multi-page HTML site ^(central\agents\web_presentation^)...
"%VENV_PYTHON%" central\agents\web_presentation\main.py
if errorlevel 1 (
    echo [ERROR] Web Presentation ^(web_presentation^) failed.
    goto :error
)
echo.

echo ========================================================================
echo   Done! All central output files have been freshly generated:
echo     - central\output\als_causes.json
echo     - central\output\als_reversals.json ^& .md
echo     - central\output\promising_treatments.json ^& .md
echo     - central\output\correlation_analysis.json ^& .md
echo     - central\output\practical_suggestions.json ^& .md
echo     - central\output\als_overview.html ^(+ 5 subpages^)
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
