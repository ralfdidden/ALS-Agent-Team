@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [FOUT] Virtuele omgeving niet gevonden op .venv\Scripts\python.exe
    echo Maak eerst de virtuele omgeving aan:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip.exe install -r requirements.txt
    exit /b 1
)

echo ============================================================
echo  ALS-Agent-Team - Volledige pijplijn wordt uitgevoerd
echo ============================================================

echo.
echo [1/4] Agent 1: Mogelijke oorzaken en risicofactoren van ALS...
.venv\Scripts\python.exe agents\als_causes\main.py --output output\als_report.json
if errorlevel 1 (
    echo [FOUT] Agent 1 ^(als_causes^) is mislukt.
    exit /b 1
)

echo.
echo [2/4] Agent 2: Gedocumenteerde ALS-reversals ^(Dr. Richard Bedlack^)...
.venv\Scripts\python.exe agents\bedlack_reversals\main.py
if errorlevel 1 (
    echo [FOUT] Agent 2 ^(bedlack_reversals^) is mislukt.
    exit /b 1
)

echo.
echo [3/4] Agent 3: Correlatie-analyse oorzaken vs. herstel ^(Top 10^)...
.venv\Scripts\python.exe agents\correlatie_analyse\main.py
if errorlevel 1 (
    echo [FOUT] Agent 3 ^(correlatie_analyse^) is mislukt.
    exit /b 1
)

echo.
echo [4/4] Agent 4: HTML-webpresentatie genereren...
.venv\Scripts\python.exe agents\web_presentatie\main.py
if errorlevel 1 (
    echo [FOUT] Webpresentatie-agent ^(web_presentatie^) is mislukt.
    exit /b 1
)

echo.
echo ============================================================
echo  Alle stappen foutloos afgerond! Gegenereerde bestanden:
echo    - output\als_report.json
echo    - output\bedlack_reversals.json
echo    - output\bedlack_reversals.md
echo    - output\correlatie_herstel.json
echo    - output\correlatie_herstel.md
echo    - output\als_overzicht.html
echo ============================================================
endlocal
