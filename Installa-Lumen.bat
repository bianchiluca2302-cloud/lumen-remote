@echo off
rem Avvia l'installazione guidata di Lumen Remote (doppio clic).
rem Mostra prima cosa verra' installato e chiede conferma; i diritti di amministratore si chiedono una volta sola.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 pause
