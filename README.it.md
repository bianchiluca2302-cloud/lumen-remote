# Lumen Remote

**Controlla il tuo PC Windows dal telefono, tramite [Tailscale](https://tailscale.com). Open source, senza limiti di sessione, senza account, senza relay nel cloud.**

Lumen Remote gira sul PC che vuoi controllare e serve una web app pensata per il telefono. La apri nel browser (o la installi come app), inserisci la password e vedi e controlli il PC: tocco, tastiera, appunti, file, audio, più monitor.

*English: see [README.md](README.md).*

<p align="center">
  <img src="docs/screenshots/01-login.png" width="190" alt="Login">
  <img src="docs/screenshots/02-sessione-tastiera.png" width="190" alt="Sessione con barra dei tasti speciali">
  <img src="docs/screenshots/03-menu.png" width="190" alt="Menu">
  <img src="docs/screenshots/04-file-manager.png" width="190" alt="File manager">
</p>

## Funzioni

| | |
|---|---|
| **Vista e controllo remoto** | Schermo in tempo reale via WebSocket, zoom a pizzico, trascinamento |
| **Due modalità di tocco** | Touchpad (cursore relativo, tap, tap a due dita, scroll a due dita) e tocco diretto |
| **Tastiera** | Tastiera del telefono, tastiere Bluetooth, Ctrl/Alt/Maiusc/Win appiccicosi, tasti funzione, frecce, scorciatoie rapide |
| **Appunti** | Testo in entrambe le direzioni |
| **Trasferimento file** | Sfoglia il PC, scarica, carica con barra di avanzamento |
| **Più monitor** | Cambio monitor dal menu |
| **Audio** | L'audio del PC sul telefono (extra opzionale, WASAPI loopback) |
| **Qualità** | Preset più fps, qualità JPEG e risoluzione massima |
| **Alimentazione** | Blocca, sospendi, riavvia, spegni, esci (con conferma) |
| **Chat** | Messaggio al PC (compare come finestra) |
| **PWA installabile** | Aggiungi alla schermata Home, schermo intero, interfaccia in italiano e inglese |

## Perché Tailscale

PC e telefono parlano direttamente in un tunnel WireGuard cifrato. Niente è esposto a Internet e non c'è nessun relay di terzi. Lumen ascolta **solo sull'indirizzo Tailscale** per impostazione predefinita.

## Installazione (un clic)

Scarica lo zip dell'installer, estrailo e fai doppio clic su **`Installa-Lumen.bat`**. Prima elenca tutto ciò che installerà (Python per tutti gli utenti, Lumen in `C:\Program Files\LumenRemote`, Tailscale, servizio, regola firewall) e chiede conferma; poi fa tutto da solo: una richiesta di amministratore, un accesso a Tailscale e una password casuale mostrata una volta sola. Servono solo PC e telefono. Lo zip lo costruisci con `python tools/make_release.py`.

## Installazione (manuale)

Serve un PC Windows 10/11 con Python 3.10 o superiore, e Tailscale sul PC e sul telefono.

```powershell
git clone https://github.com/bianchiluca2302-cloud/lumen-remote
cd lumen-remote
.\install.ps1 -Autostart
```

Oppure con pipx o pip:

```powershell
pipx install lumen-remote            # per l'audio del PC: pipx install "lumen-remote[audio]"
```

Oppure scarica `lumen.exe` dalla pagina delle Release (Python non serve).

## Uso

```powershell
lumen
```

Al primo avvio parte la **configurazione guidata**: controlla Tailscale (e lo installa con winget se vuoi), ti aiuta a scegliere la password, chiede cosa può fare il telefono, installa il servizio di Windows (una sola finestra UAC) e mostra un QR code. Puoi rifarla quando vuoi con `lumen setup` e controllare che tutto funzioni con `lumen doctor`.

Comandi utili:

```powershell
lumen setup                     # configurazione guidata passo passo
lumen doctor                    # diagnosi dei problemi con i suggerimenti per risolverli
lumen service install|status|start|stop|restart|uninstall
lumen run --tailscale-https     # pubblica anche https://<pc>.<tailnet>.ts.net (serve per gli appunti e per "installa come app")
lumen password                  # cambia la password
lumen autostart enable          # parte quando accedi a Windows
lumen config --files-root any   # il file manager vede tutto il disco (default: la tua cartella utente)
lumen config --no-power         # disattiva blocco/riavvio/spegnimento da telefono
```

### Firewall di Windows

L'installer può aprire la porta **solo agli indirizzi Tailscale**:

```powershell
.\install.ps1 -Firewall      # PowerShell come amministratore
```

### HTTPS e appunti

I browser espongono l'API degli appunti e "Aggiungi alla Home" solo su origini sicure. Con `lumen run --tailscale-https` Lumen usa `tailscale serve` per darti un vero indirizzo HTTPS dentro la tua tailnet (abilita una volta i certificati HTTPS nel pannello Tailscale). Senza HTTPS gli appunti funzionano comunque con una finestra di incolla manuale.

## Cosa non fa (ancora)

Da sapere prima di affidartici:

- **Senza il servizio**, schermata di login, richieste UAC e Ctrl+Alt+Canc non sono raggiungibili (un processo utente non vede il desktop protetto). Installa il servizio (`lumen setup`) per averli.
- Con il servizio anche le finestre con privilegi elevati accettano input, perché Lumen gira come SYSTEM.
- I giochi in fullscreen esclusivo possono risultare neri.
- Solo host Windows. Niente Wake-on-LAN, registrazione sessione, lavagna o stampa.
- Il video è JPEG su WebSocket: ottimo in una tailnet, meno efficiente di H.264/WebRTC.

## Servizio di Windows

`lumen service install` (o la configurazione guidata) registra un servizio ad avvio automatico che gira come SYSTEM e tiene attivo un helper dentro la sessione di chi sta al PC (o della schermata di accesso). Così si sbloccano login, blocco schermo, UAC e Ctrl+Alt+Canc. L'helper segue da solo il desktop attivo e riparte quando cambia l'utente. **File manager, upload e download usano i diritti dell'utente collegato, non quelli di SYSTEM.** La configurazione passa in `%ProgramData%\LumenRemote` (leggibile solo da SYSTEM e amministratori).

## Sicurezza

Leggi [SECURITY.md](SECURITY.md). In breve: password con hash scrypt, blocco per IP con attese crescenti, cookie di sessione HttpOnly SameSite=Strict, CSP rigida, controllo dei percorsi su ogni operazione sui file e ascolto solo sull'interfaccia Tailscale. Usa le ACL di Tailscale per limitare quali dispositivi raggiungono la porta.

## Roadmap

- Icona nella barra di sistema con richieste di connessione e chat dal PC
- Video H.264 / WebRTC e aggiornamenti per aree modificate
- Wake-on-LAN e registrazione delle sessioni
- Host macOS e Linux

## Sviluppo

```powershell
pip install -e ".[dev]"
pytest
ruff check src tests
```

Il protocollo tra web app e server è descritto in [PROTOCOL.md](PROTOCOL.md). Vedi [CONTRIBUTING.md](CONTRIBUTING.md).

## Licenza

MIT, vedi [LICENSE](LICENSE).
