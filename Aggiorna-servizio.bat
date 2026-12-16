@echo off
rem Porta il servizio Lumen al codice nuovo (tastiera automatica, stato per l'icona, pannello) senza reinstallare tutto.
rem Chiede i diritti di amministratore (UAC) una volta e riavvia il servizio: il telefono si riconnette da solo.
chcp 65001 >nul
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set PY=C:\Users\Administrator\AppData\Local\Programs\Python\Python311\python.exe
"%PY%" -c "from lumen_remote.setup import _secure_status_dir, SERVICE; _secure_status_dir(); import win32serviceutil as w; w.RestartService(SERVICE); print('Servizio aggiornato e riavviato.')"
if errorlevel 1 (echo Qualcosa non ha funzionato: esegui  lumen doctor) 
timeout /t 8
