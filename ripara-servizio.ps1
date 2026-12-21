<#
Fa partire il servizio di Lumen Remote quando `lumen doctor` dice "servizio Lumen: stopped" e manca la
regola del firewall (installazioni fino alla 0.1.5). Doppio clic su Ripara-Servizio.bat.

Causa: dentro l'ambiente di Lumen il servizio non trova la DLL di Python e muore subito; per questo
anche il firewall non veniva aperto. Lo script copia le DLL accanto al servizio e lo reinstalla.
#>
$ErrorActionPreference = "Stop"
$venv = Join-Path $env:ProgramFiles "LumenRemote\venv"
$lumen = Join-Path $venv "Scripts\lumen.exe"

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
         ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Write-Host "Servono i diritti di amministratore: conferma la finestra di Windows."
    try {
        Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`""
    } catch { Write-Host "Permesso negato: non e' stato fatto nulla." -ForegroundColor Red; Read-Host "Premi Invio"; exit 1 }
    exit 0
}

try {
    if (-not (Test-Path $lumen)) { throw "Lumen non e' installato in $venv : usa prima Ripara-Lumen.bat" }
    $home_ = ((Get-Content (Join-Path $venv "pyvenv.cfg")) -match '^\s*home\s*=') -replace '^\s*home\s*=\s*', ''
    $home_ = "$home_".Trim()
    Write-Host "Python di base: $home_"
    $files = @()
    $files += Get-ChildItem $home_ -Filter "python3*.dll" -ErrorAction SilentlyContinue
    $files += Get-ChildItem $home_ -Filter "vcruntime140*.dll" -ErrorAction SilentlyContinue
    $files += Get-ChildItem (Join-Path $venv "Lib\site-packages\pywin32_system32") -Filter "*.dll" -ErrorAction SilentlyContinue
    if (-not $files) { throw "DLL di Python non trovate in $home_" }
    Stop-Service LumenRemote -ErrorAction SilentlyContinue
    foreach ($f in $files) { Copy-Item $f.FullName $venv -Force; Write-Host "  copiato $($f.Name)" }

    Write-Host "`nReinstallo il servizio e apro il firewall solo per Tailscale..." -ForegroundColor Cyan
    & $lumen service install --firewall
    Write-Host ""
    & $lumen doctor
} catch {
    Write-Host "`nERRORE: $($_.Exception.Message)" -ForegroundColor Red
}
Write-Host ""
Read-Host "Premi Invio per chiudere"
