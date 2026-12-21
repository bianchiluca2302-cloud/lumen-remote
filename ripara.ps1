<#
Ripara un'installazione di Lumen Remote rimasta a meta' (doppio clic su Ripara-Lumen.bat).

1. Controlla che Tailscale sia installato e collegato (se serve apre l'accesso nel browser).
2. Chiede se Lumen deve partire da solo all'accensione del PC.
3. Reinstalla Lumen con install.ps1 di questa cartella (una richiesta di amministratore).
4. Se la password non si puo' rivedere da questo account, ne crea una nuova e la mostra.
5. Avvia l'icona vicino all'orologio: da li' si apre il pannello.

Va lanciato dall'account Windows che usa il PC, NON "come amministratore":
la password si salva nel profilo di chi lancia lo script.
#>
param([int]$Port = 7755)

$ErrorActionPreference = "Stop"
$InstallDir = Join-Path $env:ProgramFiles "LumenRemote"
$Scripts = Join-Path $InstallDir "venv\Scripts"
$Lumen = Join-Path $Scripts "lumen.exe"
$PyW = Join-Path $Scripts "pythonw.exe"

function Write-Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Ask-Yes($question) {
    $a = Read-Host "$question [S/n]"
    return (-not $a) -or ($a.Trim().ToLower() -in @("s", "si", "y", "yes"))
}
function Get-TailscaleExe {
    $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $p = "$env:ProgramFiles\Tailscale\tailscale.exe"
    if (Test-Path $p) { return $p }
    return $null
}
function Get-TailscaleIp($ts) {
    try {
        $ip = (& $ts ip -4 2>$null | Select-Object -First 1)
        if ($ip -and $ip.Trim() -match '^100\.') { return $ip.Trim() }
    } catch { }
    return $null
}
function Test-TrayRunning {
    $p = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*lumen_remote tray*" }
    return [bool]$p
}

Write-Host "RIPARAZIONE DI LUMEN REMOTE" -ForegroundColor Green
Write-Host "Sistema servizio, icona vicino all'orologio, pannello e password. Puoi rilanciarlo quante volte vuoi."

if (-not (Test-Path (Join-Path $PSScriptRoot "install.ps1"))) {
    Write-Host "Manca install.ps1 in questa cartella: estrai TUTTO lo zip e rilancia." -ForegroundColor Red
    Read-Host "Premi Invio per chiudere"; exit 1
}

# ---------------------------------------------------------------- 1. Tailscale
Write-Step "Tailscale"
$ts = Get-TailscaleExe
if (-not $ts) {
    Write-Host "Tailscale non e' installato: lo installa il passo successivo, poi accedi nel browser che si apre."
} else {
    $ip = Get-TailscaleIp $ts
    if (-not $ip) {
        Write-Host "Tailscale e' installato ma NON collegato. Si apre il browser: accedi con lo stesso account del telefono."
        Start-Process -FilePath $ts -ArgumentList "up" -WindowStyle Hidden
        for ($i = 0; $i -lt 90 -and -not $ip; $i++) { Start-Sleep -Seconds 2; $ip = Get-TailscaleIp $ts }
    }
    if ($ip) { Write-Host "Collegato: questo PC e' $ip" -ForegroundColor Green }
    else {
        Write-Host "Tailscale non risulta ancora collegato. Clicca l'icona di Tailscale vicino all'orologio, accedi e rilancia questo script." -ForegroundColor Yellow
        Read-Host "Premi Invio per chiudere"; exit 1
    }
}

# ---------------------------------------------------------------- 2. avvio automatico
Write-Step "Avvio automatico"
Write-Host "Se rispondi S, Lumen parte da solo a ogni accensione del PC (anche prima di entrare in Windows)"
Write-Host "e l'icona compare vicino all'orologio a ogni accesso. Se rispondi n, lo avvii tu dal menu Start."
$autostart = Ask-Yes "Vuoi che Lumen parta da solo all'avvio del PC?"

# ---------------------------------------------------------------- 3. reinstallazione
Write-Step "Installazione (conferma la finestra di amministratore che compare)"
Write-Host "Si apre una seconda finestra: quando scrive 'Premi Invio per chiudere', premi Invio li' e torna qui."
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($InstallDir, [StringComparison]::OrdinalIgnoreCase) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "install.ps1") -Confirmed -Port $Port
if (-not (Test-Path $Lumen)) {
    Write-Host "L'installazione non e' andata a buon fine. Se la seconda finestra mostrava un ERRORE, fotografalo;" -ForegroundColor Red
    Write-Host "altrimenti riavvia il PC e rilancia questo script." -ForegroundColor Red
    Read-Host "Premi Invio per chiudere"; exit 1
}

if (-not $autostart) {
    Write-Host "Disattivo l'avvio automatico (seconda conferma di amministratore)..."
    $cmd = "sc.exe config LumenRemote start= demand | Out-Null; " +
           "Remove-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run' -Name LumenRemoteTray -ErrorAction SilentlyContinue"
    try { Start-Process powershell.exe -ArgumentList "-NoProfile", "-Command", $cmd -Verb RunAs -Wait -WindowStyle Hidden }
    catch { Write-Host "Permesso negato: l'avvio automatico resta attivo." -ForegroundColor Yellow }
}

# ---------------------------------------------------------------- 4. password
Write-Step "Password"
& $Lumen password --show
if ($LASTEXITCODE -ne 0) {
    Write-Host "La password non si puo' rivedere da questo account Windows."
    if (Ask-Yes "Ne creo una nuova (quella vecchia smette di funzionare)?") {
        & $Lumen password --generate
        Write-Host "Annotala: la rivedi quando vuoi dal menu Start, 'Lumen Remote - Mostra password'." -ForegroundColor Green
    }
}

# ---------------------------------------------------------------- 5. icona e pannello
Write-Step "Icona vicino all'orologio"
if (Test-TrayRunning) {
    Write-Host "L'icona e' gia' attiva."
} elseif (Test-Path $PyW) {
    Start-Process -FilePath $PyW -ArgumentList "-m", "lumen_remote", "tray"
    Start-Sleep -Seconds 3
    Write-Host "Avviata."
}
Write-Host "Clicca l'icona di Lumen vicino all'orologio (se non la vedi, apri la freccina ^): si apre il pannello"
Write-Host "con il QR da inquadrare col telefono, la password e le impostazioni."

Write-Step "Controllo finale"
& $Lumen doctor
if ((Get-Service LumenRemote -ErrorAction SilentlyContinue).Status -ne "Running") {
    & (Join-Path $PSScriptRoot "diagnosi.ps1")
    Write-Host "`nIl servizio non e' partito: fotografa TUTTA questa finestra e mandala." -ForegroundColor Red
}

Write-Host ""
Read-Host "Fatto. Premi Invio per chiudere questa finestra"
