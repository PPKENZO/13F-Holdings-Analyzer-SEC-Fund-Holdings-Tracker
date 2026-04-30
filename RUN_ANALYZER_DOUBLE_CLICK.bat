@echo off
setlocal
title 13F Holdings Analyzer - Full Run

cd /d "%~dp0"

echo ==============================================================
echo   13F Holdings Analyzer
echo   Fetch all funds from config\funds.txt, then build analysis.
echo   Failed funds will be skipped and listed in the final summary.
echo ==============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run_all.ps1"

echo.
echo ==============================================================
echo   Finished. Reports are in:
echo   reports\fund_reports
echo   reports\institutional_analysis
echo ==============================================================
pause
