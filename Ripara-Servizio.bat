@echo off
rem Fa partire il servizio di Lumen Remote se `lumen doctor` dice "servizio Lumen: stopped" (doppio clic).
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ripara-servizio.ps1"
