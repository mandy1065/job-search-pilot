@echo off
REM Double-click this file to search for jobs and open your job board.
cd /d "%~dp0"
python pilot.py search
python pilot.py dashboard
pause
