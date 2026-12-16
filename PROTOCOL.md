# Lumen Remote - protocollo

Contratto tra backend (`src/lumen_remote/*.py`) e frontend (`src/lumen_remote/web/`).
Il frontend e' servito dallo stesso server: tutte le URL sono relative alla stessa origine.

## Autenticazione

Cookie di sessione `lumen_session` (HttpOnly, SameSite=Strict), impostato dal login.

| Metodo e percorso | Corpo | Risposta |
|---|---|---|
| `POST /api/login` | `{"password": "..."}` | 200 `{"ok":true}` + cookie · 401 `{"ok":false,"error":"bad_password"}` · 429 `{"ok":false,"error":"rate_limited","retry_after":30}` |
| `GET /api/session` | - | 200 `{"ok":true}` se loggato, altrimenti 401 |
| `POST /api/logout` | - | 200 `{"ok":true}` |

Ogni altra API e il WebSocket rispondono 401 senza cookie valido.

## API HTTP (richiedono login)

`GET /api/info` ->
```json
{"version":"0.1.0","hostname":"PC-LUCA","os":"Windows 11",
 "monitors":[{"id":1,"width":1920,"height":1080,"left":0,"top":0,"primary":true}],
 "features":{"audio":true,"clipboard":true,"files":true,"power":true,"sas":false},
 "filesRoot":"C:\\Users\\Luca"}
```
`filesRoot` vuoto = nessun limite. `features.sas` = Ctrl+Alt+Canc disponibile, `features.service` = gira come servizio di sistema.
`filesRoot` e' vuoto anche quando nessun utente ha fatto l'accesso (file manager non disponibile: 403 `no_user`).

`GET /api/files?path=<percorso assoluto>` (path vuoto = filesRoot o home) ->
```json
{"path":"C:\\Users\\Luca\\Documenti","parent":"C:\\Users\\Luca",
 "entries":[{"name":"a.txt","dir":false,"size":120,"mtime":1760000000}],
 "drives":["C:\\","D:\\"]}
```
Errori: 403 `{"error":"outside_root"}`, 404 `{"error":"not_found"}`.

`GET /api/download?path=<file>` -> flusso del file con `Content-Disposition: attachment`.

`POST /api/upload?dir=<cartella>&name=<nome file>` con corpo binario grezzo
(`application/octet-stream`) -> `{"ok":true,"path":"..."}`. Errori: 403, 409 `{"error":"exists"}`
(riprovare con `&overwrite=1`), 413 `{"error":"too_large"}`. Il frontend usa XHR per mostrare il progresso.

`POST /api/power` con `{"action":"lock|sleep|restart|shutdown|logoff"}` -> `{"ok":true}`.

`GET /api/update[?force=1]` -> `{"current","configured","latest","available","url","notes","canInstall","reason","busy","error"}`.
Controlla l'ultima release GitHub (cache 6 h). `reason`: `no_service`, `no_venv`, `not_windows`, `no_assets` o vuoto.

`POST /api/update` -> `{"ok":true,"restarting":true}` (poi l'helper si chiude e il servizio lo riavvia) ·
409 `{"ok":false,"error":"no_service|no_update|no_assets|busy|checksum_mismatch|pip_failed|..."}` · 502 `download_failed`.
Il client ricarica la pagina quando `hello.version` cambia.
Il frontend chiede sempre conferma prima di restart, shutdown e logoff.

## WebSocket `/ws`

Appena connesso il server invia:
```json
{"t":"hello","version":"0.1.0","hostname":"PC-LUCA","monitors":[...],"active":1,
 "features":{...},"cfg":{"monitor":1,"fps":15,"quality":60,"maxWidth":1600,"audio":false}}
```
Lo streaming parte subito con la configurazione di default.

### Server -> client, binari (primo byte = tipo)

- **Video** `0x01`: `[1][monitor u8][width u16][height u16][seq u32][JPEG...]`, interi big-endian.
  `width` e `height` sono le dimensioni in pixel del JPEG. Il server invia solo frame cambiati:
  il client tiene l'ultimo. **Backpressure**: dopo aver disegnato un frame il client invia
  `{"t":"ack","seq":N}`; il server non tiene piu' di 2 frame senza ack.
- **Audio** `0x02`: `[2][channels u8][rate u32][PCM int16 little-endian interleaved...]`.
  Inviato solo se `cfg.audio` e' true.

### Server -> client, testo JSON

| Messaggio | Significato |
|---|---|
| `{"t":"cur","x":0.5,"y":0.3,"vis":true}` | posizione del cursore del PC, normalizzata sul monitor attivo, max 30/s |
| `{"t":"clip","text":"..."}` | gli appunti del PC sono cambiati (o risposta a `clipget`) |
| `{"t":"monitors","list":[...],"active":1}` | cambiata la lista dei monitor o il monitor attivo |
| `{"t":"cfg","cfg":{...}}` | configurazione effettiva dopo un `cfg` del client |
| `{"t":"textfocus","on":true}` | sul PC il focus e' entrato (true) o uscito (false) da un campo di testo; il client apre/chiude la tastiera. Rimandato a ogni `focuscheck` |
| `{"t":"desktop","name":"Winlogon","secure":true}` | (solo servizio) il desktop di input e' cambiato: `secure` true = login, blocco o UAC |
| `{"t":"pong","ts":123}` | risposta a `ping`, stesso `ts` |
| `{"t":"chat","text":"...","from":"host"}` | messaggio di chat dal PC |
| `{"t":"error","code":"sas_unsupported","message":"..."}` | errore non fatale |
| `{"t":"bye","reason":"kicked|server_stop"}` | il server chiude la sessione |

### Client -> server, testo JSON

| Messaggio | Significato |
|---|---|
| `{"t":"cfg","monitor":1,"fps":15,"quality":60,"maxWidth":1600,"audio":false}` | qualsiasi sottoinsieme dei campi. fps 1-30, quality 10-95, maxWidth 480-3840 |
| `{"t":"move","x":0.5,"y":0.3}` | posiziona il cursore (coordinate normalizzate sul monitor attivo, 0..1) |
| `{"t":"rel","dx":12,"dy":-4}` | muove il cursore in modo relativo, in pixel del PC (modalita' touchpad) |
| `{"t":"btn","b":"left\|right\|middle","d":true}` | pressione (`d` true) o rilascio (`d` false) di un pulsante |
| `{"t":"wheel","dx":0,"dy":1}` | rotella in tacche, `dy` positivo = scorre verso il basso, ammessi decimali |
| `{"t":"key","code":"KeyA","d":true}` | tasto fisico, `code` e' `KeyboardEvent.code` del browser |
| `{"t":"text","s":"ciao"}` | testo Unicode digitato (tastiere dei telefoni) |
| `{"t":"combo","codes":["ControlLeft","KeyC"]}` | preme i tasti in ordine e li rilascia al contrario |
| `{"t":"sas"}` | Ctrl+Alt+Canc (solo se `features.sas`) |
| `{"t":"releaseall"}` | rilascia tutti i tasti e i pulsanti tenuti premuti |
| `{"t":"clip","text":"..."}` | imposta gli appunti del PC |
| `{"t":"clipget"}` | chiede gli appunti del PC |
| `{"t":"chat","text":"..."}` | messaggio di chat verso il PC |
| `{"t":"ping","ts":123}` | misura della latenza |
| `{"t":"focuscheck"}` | chiede di rimandare subito lo stato `textfocus` (dopo ogni tocco) |
| `{"t":"ack","seq":N}` | frame N disegnato |

`code` supportati: lettere `KeyA..KeyZ`, cifre `Digit0..9`, `Numpad0..9`, `F1..F24`, `Enter`, `Escape`,
`Backspace`, `Tab`, `Space`, frecce `ArrowUp/Down/Left/Right`, `Home`, `End`, `PageUp`, `PageDown`,
`Insert`, `Delete`, `ShiftLeft/Right`, `ControlLeft/Right`, `AltLeft/Right`, `MetaLeft/Right` (tasto Windows),
`ContextMenu`, `CapsLock`, punteggiatura (`Minus`, `Equal`, `BracketLeft`, `BracketRight`, `Backslash`,
`Semicolon`, `Quote`, `Backquote`, `Comma`, `Period`, `Slash`, `IntlBackslash`), `PrintScreen`,
`ScrollLock`, `Pause`, `NumLock`, `NumpadAdd/Subtract/Multiply/Divide/Decimal/Enter`.

## Funzioni attese dall'interfaccia

Vista schermo con zoom a pizzico e trascinamento, cursore remoto disegnato lato client, due modalita'
(touchpad e tocco diretto), tastiera del telefono, barra dei tasti speciali (Esc, Tab, Ctrl, Alt, Shift, Win,
frecce, F1-F12, Ctrl+Alt+Canc), scorciatoie rapide (copia, incolla, tutto, annulla), selezione monitor,
qualita' e fps, audio, appunti condivisi, file manager con upload e download, chat, azioni di
alimentazione, indicatore di latenza, schermo intero, lingue italiano e inglese, installabile come PWA.
