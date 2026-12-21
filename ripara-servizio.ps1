<#
Fa partire il servizio di Lumen Remote quando `lumen doctor` dice "servizio Lumen: stopped" e manca la
regola del firewall (installazioni fino alla 0.1.5). Doppio clic su Ripara-Servizio.bat.

1. Aggiorna Lumen alla versione di questa cartella (la wheel nello zip).
2. Copia le DLL di Python accanto a pythonservice.exe (senza, il servizio muore con C0000135).
3. Reinstalla e avvia il servizio, apre il firewall solo per Tailscale.
4. Se il servizio non parte, mostra l'errore, il log e gli eventi di Windows: basta una foto di questa finestra.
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

function Show-State {
    Write-Host "`n--- Stato servizio ---" -ForegroundColor Yellow
    sc.exe query LumenRemote
    Write-Host "`n--- Ultime righe di service.log ---" -ForegroundColor Yellow
    $log = Join-Path $data "service.log"
    if (Test-Path $log) { Get-Content $log -Tail 15 } else { Write-Host "(nessun service.log in ${data}: il servizio non e' mai arrivato a scrivere)" }
    Write-Host "`n--- Eventi di Windows sul servizio ---" -ForegroundColor Yellow
    try {
        Get-WinEvent -FilterHashtable @{ LogName = "System"; ProviderName = "Service Control Manager" } -MaxEvents 40 -ErrorAction Stop |
            Where-Object { $_.Message -like "*Lumen*" } | Select-Object -First 4 |
            ForEach-Object { "{0}  {1}" -f $_.TimeCreated.ToString("HH:mm:ss"), ($_.Message -replace "\s+", " ") }
    } catch { Write-Host "(nessun evento)" }
    Write-Host "`n--- Cartella di configurazione ---" -ForegroundColor Yellow
    if (Test-Path $data) { Get-ChildItem $data -Name } else { Write-Host "(manca $data)" }
}

try {
    if (-not (Test-Path $lumen)) { throw "Lumen non e' installato in ${venv} - usa prima Ripara-Lumen.bat" }

    Write-Host "1/4 Aggiorno Lumen" -ForegroundColor Cyan
    $wheel = Get-ChildItem $PSScriptRoot -Filter "lumen_remote-*.whl" | Sort-Object Name -Descending | Select-Object -First 1
    Stop-Service LumenRemote -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    if ($wheel) {
        & $py -m pip install --quiet --force-reinstall --no-deps $wheel.FullName
        if ($LASTEXITCODE -ne 0) { Write-Host "  aggiornamento non riuscito (continuo comunque)" -ForegroundColor Yellow }
    } else { Write-Host "  wheel non trovata nella cartella (continuo comunque)" -ForegroundColor Yellow }
    & $lumen --version

    Write-Host "`n2/4 Copio le DLL di Python accanto al servizio" -ForegroundColor Cyan
    $home_ = (((Get-Content (Join-Path $venv "pyvenv.cfg")) -match '^\s*home\s*=') -replace '^\s*home\s*=\s*', '' | Select-Object -First 1)
    $home_ = "$home_".Trim()
    Write-Host "  Python di base: ${home_}"
    $files = @()
    $files += Get-ChildItem $home_ -Filter "python3*.dll" -ErrorAction SilentlyContinue
    $files += Get-ChildItem $home_ -Filter "vcruntime140*.dll" -ErrorAction SilentlyContinue
    $files += Get-ChildItem (Join-Path $venv "Lib\site-packages\pywin32_system32") -Filter "*.dll" -ErrorAction SilentlyContinue
    if (-not $files) { throw "DLL di Python non trovate in $home_" }
    foreach ($f in $files) { Copy-Item $f.FullName $venv -Force; Write-Host "  copiato $($f.Name)" }

    Write-Host "`n3/4 Reinstallo e avvio il servizio, apro il firewall per Tailscale" -ForegroundColor Cyan
    & $lumen service install --firewall

    Write-Host "`n4/4 Controllo" -ForegroundColor Cyan
    & $lumen doctor
    if ((Get-Service LumenRemote -ErrorAction SilentlyContinue).Status -ne "Running") { Show-State }
} catch {
    Write-Host "`nERRORE: $($_.Exception.Message)" -ForegroundColor Red
    Show-State
}
Write-Host ""
Read-Host "Premi Invio per chiudere"
