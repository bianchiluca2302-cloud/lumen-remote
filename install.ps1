<#
  Installer di Lumen Remote per Windows (un solo comando, tutto automatico).

  Mostra prima tutto quello che verra' installato e chiede conferma. Poi:
    1. Python per tutti gli utenti (solo se manca)       - winget
    2. Lumen Remote in C:\Program Files\LumenRemote      - cartella scrivibile solo dagli amministratori
    3. Tailscale (solo se manca) e accesso al tuo account
    4. Password casuale, servizio Windows, regola firewall solo per Tailscale

  Uso:  tasto destro su Installa-Lumen.bat > Esegui   (oppure  .\install.ps1  da PowerShell)
        .\install.ps1 -DryRun     mostra il piano senza modificare nulla
#>
[CmdletBinding()]
param(
    [switch]$Confirmed,   # uso interno: conferma gia' data prima della richiesta di amministratore
    [switch]$DryRun,
    [int]$Port = 7755
)

$ErrorActionPreference = "Stop"
$InstallDir = Join-Path $env:ProgramFiles "LumenRemote"
$VenvDir = Join-Path $InstallDir "venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"

function Write-Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Test-Admin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Find-MachinePython {
    # Solo Python installati per tutti gli utenti (cartelle scrivibili dai soli amministratori).
    $candidates = @()
    $candidates += Get-ChildItem -Path "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue
    $candidates += Get-ChildItem -Path "$env:SystemDrive\Python3*\python.exe" -ErrorAction SilentlyContinue
    foreach ($c in $candidates | Sort-Object FullName -Descending) {
        try {
            $ok = & $c.FullName -c "import sys; print(sys.version_info >= (3,10))" 2>$null
            if ($ok -eq "True") { return $c.FullName }
        } catch { }
    }
    return $null
}

function Find-Wheel {
    Get-ChildItem -Path $PSScriptRoot -Filter "lumen_remote-*.whl" -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -First 1
}

function Get-TailscaleExe {
    $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $p = "$env:ProgramFiles\Tailscale\tailscale.exe"
    if (Test-Path $p) { return $p }
    return $null
}

# ------------------------------------------------------------------------------ piano
$py = Find-MachinePython
$ts = Get-TailscaleExe
$svc = Get-Service -Name LumenRemote -ErrorAction SilentlyContinue
$wheel = Find-Wheel

$plan = @(
    @{ todo = (-not $py);  title = "Python 3 per tutti gli utenti";
       detail = "winget install Python.Python.3.12 --scope machine (circa 30 MB)" },
    @{ todo = $true;       title = "Lumen Remote in $InstallDir";
       detail = "ambiente Python dedicato, scrivibile solo dagli amministratori; dipendenze scaricate da pypi.org" },
    @{ todo = (-not $ts);  title = "Tailscale (rete privata cifrata PC <-> telefono)";
       detail = "winget oppure download ufficiale da tailscale.com; poi accedi con il tuo account nel browser" },
    @{ todo = $true;       title = "Password di accesso casuale";
       detail = "generata sul momento e mostrata una sola volta; salvata solo come hash, mai in chiaro" },
    @{ todo = ($null -eq $svc); title = "Servizio Windows 'Lumen Remote' (avvio automatico, come SYSTEM)";
       detail = "serve per controllare schermata di accesso, UAC e Ctrl+Alt+Canc" },
    @{ todo = $true;       title = "Regola firewall: porta $Port aperta solo alla rete Tailscale";
       detail = "100.64.0.0/10: nessun accesso da Internet o dalla rete locale" },
    @{ todo = $true;       title = "Comando 'lumen' nel PATH di sistema";
       detail = "per gestire tutto da terminale: lumen doctor, lumen password, lumen service ..." }
)

Write-Host ""
Write-Host "Lumen Remote - installazione automatica" -ForegroundColor Green
Write-Host "Controlla il tuo PC dal telefono, tramite Tailscale. Nessun cloud, nessun account Lumen."
Write-Host "`nEcco cosa verra' installato o modificato su questo PC:`n"
foreach ($item in $plan) {
    $tag = if ($item.todo) { "DA FARE" } else { "gia' ok " }
    $color = if ($item.todo) { "Yellow" } else { "DarkGray" }
    Write-Host ("  [{0}]  {1}" -f $tag, $item.title) -ForegroundColor $color
    Write-Host ("             {0}" -f $item.detail) -ForegroundColor DarkGray
}
Write-Host "`nNon viene inviato nulla a nessuno: solo i download ufficiali di Python, Tailscale e dei componenti."
Write-Host "Per rimuovere tutto in seguito:  lumen service uninstall`n"

if ($DryRun) { Write-Host "(prova: non e' stato modificato nulla)"; exit 0 }

if (-not $Confirmed) {
    $answer = Read-Host "Vuoi procedere con l'installazione? [S/n]"
    if ($answer -and $answer.Trim().ToLower() -notin @("s", "si", "sì", "y", "yes")) {
        Write-Host "Annullato: non e' stato modificato nulla."
        exit 0
    }
}

# ----------------------------------------------------------- amministratore (una sola volta)
if (-not (Test-Admin)) {
    Write-Host "`nServono i diritti di amministratore: conferma la finestra di Windows che sta per comparire."
    $argList = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`"", "-Confirmed", "-Port", $Port)
    try {
        Start-Process -FilePath "powershell.exe" -ArgumentList $argList -Verb RunAs -Wait
    } catch {
        Write-Host "Permesso di amministratore negato: non e' stato modificato nulla." -ForegroundColor Red
        exit 1
    }
    exit 0
}

try {
    # 1 - Python
    Write-Step "Python"
    if (-not $py) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            throw "winget non disponibile: installa Python 3.12 per tutti gli utenti da https://www.python.org/downloads/ (opzione 'Install for all users') e rilancia."
        }
        winget install --id Python.Python.3.12 -e --scope machine --silent --accept-package-agreements --accept-source-agreements
        $py = Find-MachinePython
        if (-not $py) { throw "Python installato ma non trovato: riavvia PowerShell e rilancia lo script." }
    }
    Write-Host "Uso $py"

    # 2 - Lumen nell'ambiente dedicato
    Write-Step "Installazione di Lumen Remote"
    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    & icacls $InstallDir /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX" | Out-Null
    Stop-Service -Name LumenRemote -ErrorAction SilentlyContinue
    # chiude icona, pannello e helper che girano dall'ambiente: altrimenti i loro file sono bloccati e
    # la cancellazione si ferma a meta' lasciando Lumen senza il comando 'lumen'
    for ($try = 0; $try -lt 3 -and (Test-Path $VenvDir); $try++) {
        Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($InstallDir, [StringComparison]::OrdinalIgnoreCase) } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Seconds 2
        Remove-Item -Recurse -Force $VenvDir -ErrorAction SilentlyContinue
    }
    if (Test-Path $VenvDir) { throw "non riesco a sostituire $VenvDir (file in uso): riavvia il PC e rilancia." }
    & $py -m venv $VenvDir
    & $VenvPy -m pip install --quiet --upgrade pip
    if ($wheel) { & $VenvPy -m pip install --quiet $wheel.FullName }
    elseif (Test-Path (Join-Path $PSScriptRoot "pyproject.toml")) { & $VenvPy -m pip install --quiet $PSScriptRoot }
    else { & $VenvPy -m pip install --quiet lumen-remote }
    if ($LASTEXITCODE -ne 0) { throw "installazione dei componenti non riuscita (controlla la connessione a Internet)." }
    $postinstall = Join-Path $VenvDir "Scripts\pywin32_postinstall.py"
    if (Test-Path $postinstall) { & $VenvPy $postinstall -install 2>&1 | Out-Null }

    # comando 'lumen' nel PATH di sistema
    $scripts = Join-Path $VenvDir "Scripts"
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    if ($machinePath -notlike "*$scripts*") {
        [Environment]::SetEnvironmentVariable("Path", "$machinePath;$scripts", "Machine")
    }

    # collegamento nel menu Start per rivedere la password (la decifra solo l'account che l'ha creata)
    try {
        $lnkDir = Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs"
        $shell = New-Object -ComObject WScript.Shell
        $lnk = $shell.CreateShortcut((Join-Path $lnkDir "Lumen Remote - Mostra password.lnk"))
        $lnk.TargetPath = "$env:SystemRoot\System32\cmd.exe"
        $lnk.Arguments = "/c `"`"$scripts\lumen.exe`" password --show & pause`""
        $lnk.Description = "Mostra la password di accesso di Lumen Remote"
        $lnk.Save()
    } catch { }

    # 3-4 - Tailscale, password, servizio, firewall: tutto automatico, la conferma e' gia' stata data
    Write-Step "Configurazione automatica"
    & $VenvPy -m lumen_remote setup --auto --yes
    $code = $LASTEXITCODE
    if ($code -ne 0) { Write-Host "`nLa configurazione ha segnalato un problema: esegui  lumen doctor" -ForegroundColor Yellow }
} catch {
    Write-Host "`nERRORE: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Nulla di pericoloso e' rimasto a meta': puoi rilanciare lo script."
}

Write-Host ""
Read-Host "Premi Invio per chiudere questa finestra"
