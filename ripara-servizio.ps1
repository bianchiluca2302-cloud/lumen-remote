<#
Fa partire il servizio di Lumen Remote quando `lumen doctor` dice "servizio Lumen: stopped" e manca la
regola del firewall (installazioni fino alla 0.1.5). Doppio clic su Ripara-Servizio.bat.

1. Aggiorna Lumen alla versione di questa cartella (la wheel nello zip).
2. Reinstalla e avvia il servizio, apre il firewall solo per Tailscale.
3. Se il servizio non parte, mostra l'errore, il log e gli eventi di Windows: basta una foto di questa finestra.
#>
$ErrorActionPreference = "Continue"
$venv = Join-Path $env:ProgramFiles "LumenRemote\venv"
$lumen = Join-Path $venv "Scripts\lumen.exe"
$py = Join-Path $venv "Scripts\python.exe"
$data = Join-Path $env:ProgramData "LumenRemote"

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
         ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Write-Host "Servono i diritti di amministratore: conferma la finestra di Windows."
    try {
        Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`""
    } catch { Write-Host "Permesso negato: non e' stato fatto nulla." -ForegroundColor Red; Read-Host "Premi Invio"; exit 1 }
    exit 0
}

function Show-State { & (Join-Path $PSScriptRoot "diagnosi.ps1") }

try {
    if (-not (Test-Path $lumen)) { throw "Lumen non e' installato in ${venv} - usa prima Ripara-Lumen.bat" }

    Write-Host "1/3 Aggiorno Lumen" -ForegroundColor Cyan
    $wheel = Get-ChildItem $PSScriptRoot -Filter "lumen_remote-*.whl" | Sort-Object Name -Descending | Select-Object -First 1
    Stop-Service LumenRemote -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    if ($wheel) {
        & $py -m pip install --quiet --force-reinstall --no-deps $wheel.FullName
        if ($LASTEXITCODE -ne 0) { Write-Host "  aggiornamento non riuscito (continuo comunque)" -ForegroundColor Yellow }
    } else { Write-Host "  wheel non trovata nella cartella (continuo comunque)" -ForegroundColor Yellow }
    & $lumen --version

    Write-Host "`n2/3 Reinstallo e avvio il servizio, apro il firewall per Tailscale" -ForegroundColor Cyan
    & $lumen service install --firewall

    Write-Host "`n3/3 Controllo" -ForegroundColor Cyan
    & $lumen doctor
    if ((Get-Service LumenRemote -ErrorAction SilentlyContinue).Status -ne "Running") { Show-State }
} catch {
    Write-Host "`nERRORE: $($_.Exception.Message)" -ForegroundColor Red
    Show-State
}
Write-Host ""
Read-Host "Premi Invio per chiudere"
