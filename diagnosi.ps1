<#
Diagnosi del servizio Lumen Remote quando non parte (errore 1053 o "stopped").
Mostra: percorso del servizio, avvio di prova in questa console (con l'errore Python vero),
eventi di Windows, service.log. Basta una foto di questa finestra.
#>
$ErrorActionPreference = "Continue"
$data = Join-Path $env:ProgramData "LumenRemote"
$key = "HKLM:\SYSTEM\CurrentControlSet\Services\LumenRemote"

Write-Host "`n===== DIAGNOSI SERVIZIO =====" -ForegroundColor Yellow
sc.exe query LumenRemote | Select-String "STATO|STATE|WIN32_EXIT|SERVICE_EXIT"
$img = (Get-ItemProperty $key -ErrorAction SilentlyContinue).ImagePath
Write-Host "Eseguibile: $img"
$cls = (Get-ItemProperty "$key\PythonClass" -ErrorAction SilentlyContinue).'(default)'
Write-Host "Classe:     $cls"

if ($img) {
    $exe = $img.Trim().Trim('"')
    if (Test-Path $exe) {
        $dir = Split-Path $exe
        Write-Host "Accanto all'eseguibile: $((Get-ChildItem $dir -Filter *.dll -Name) -join ', ')"
        Get-Content (Join-Path $dir "pyvenv.cfg"), (Join-Path (Split-Path $dir) "pyvenv.cfg") -ErrorAction SilentlyContinue | Select-String "home|version"
        Write-Host "`n--- Avvio di prova (15 secondi) ---" -ForegroundColor Yellow
        $out = Join-Path $env:TEMP "lumen-diag-out.txt"; $err = Join-Path $env:TEMP "lumen-diag-err.txt"
        $p = Start-Process $exe -ArgumentList "-debug", "LumenRemote" -PassThru -NoNewWindow `
             -RedirectStandardOutput $out -RedirectStandardError $err
        if (-not $p.WaitForExit(15000)) {
            Write-Host "(resta acceso: l'avvio di prova funziona)" -ForegroundColor Green
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        } else { Write-Host "(si e' chiuso da solo)" -ForegroundColor Red }
        foreach ($f in $out, $err) {
            if (-not (Test-Path $f)) { continue }
            $bytes = [IO.File]::ReadAllBytes($f)
            $text = if ($bytes -contains 0) { [Text.Encoding]::Unicode.GetString($bytes) } else { [Text.Encoding]::Default.GetString($bytes) }
            $text -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last 20
        }
        Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object { $_.ParentProcessId -eq $p.Id } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    } else { Write-Host "L'eseguibile del servizio NON esiste." -ForegroundColor Red }
}

Write-Host "`n--- Eventi di Windows ---" -ForegroundColor Yellow
foreach ($log in "Application", "System") {
    try {
        Get-WinEvent -LogName $log -MaxEvents 300 -ErrorAction Stop |
            Where-Object { $_.ProviderName -match "Lumen|Python" -or $_.Message -like "*LumenRemote*" -or $_.Message -like "*Lumen Remote*" } |
            Select-Object -First 3 |
            ForEach-Object {
                $m = if ($_.Message) { $_.Message } else { ($_.Properties | ForEach-Object { $_.Value }) -join " " }
                $m = "$m" -replace "\s+", " "
                "[{0} {1}] {2}" -f $log, $_.TimeCreated.ToString("HH:mm:ss"), $m.Substring(0, [Math]::Min(500, $m.Length))
            }
    } catch { }
}

Write-Host "`n--- service.log ---" -ForegroundColor Yellow
$sl = Join-Path $data "service.log"
if (Test-Path $sl) { Get-Content $sl -Tail 10 } else { Write-Host "(nessun service.log: il servizio non e' mai arrivato a partire)" }
