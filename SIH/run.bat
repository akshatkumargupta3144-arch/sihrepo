@echo off
title Kharid Saathi - SIH 2026 PS 26032
cd /d "%~dp0"
echo ===================================================
echo   Kharid Saathi - Farmer Slot Booking & Queue
echo   Smart India Hackathon 2026 - Problem Statement 26032
echo   Dept of Consumer Affairs, Food & Public Distribution
echo ===================================================
echo Starting Flask Server with SQLite backend...
start http://127.0.0.1:5000
py app.py
pause
