@echo off
rem Ripara un'installazione di Lumen Remote rimasta a meta' (doppio clic, NON "esegui come amministratore").
rem Controlla Tailscale, chiede l'avvio automatico, reinstalla, sistema la password e avvia l'icona.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ripara.ps1"
if errorlevel 1 pause
