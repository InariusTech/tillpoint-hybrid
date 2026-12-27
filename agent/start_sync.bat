@echo off
title TillPoint sync
cd /d "%~dp0"
:loop
python run_sync.py
echo Sync stopped. Restarting in 10 seconds...
timeout /t 10 /nobreak >nul
goto loop
