// Stringhe italiano / inglese.
const it = {
  'login.sub': 'Controlla il tuo PC da qui, in sicurezza.',
  'login.password': 'Password',
  'login.submit': 'Connetti',
  'login.foot': 'Connessione privata sulla tua rete Tailscale',
  'login.bad': 'Password non corretta. Riprova.',
  'login.wait': 'Troppi tentativi. Riprova tra {s} s',
  'login.net': 'Impossibile raggiungere il PC. Controlla la connessione.',
  'login.retryin': 'Riprova tra {s} s',

  'aria.language': 'Cambia lingua', 'aria.showpw': 'Mostra o nascondi la password',
  'aria.status': 'Stato della connessione', 'aria.monitor': 'Cambia schermo', 'aria.pan': 'Sposta la vista', 'aria.fit': 'Adatta allo schermo',
  'aria.mode': 'Cambia modalità di controllo', 'aria.keyboard': 'Tastiera', 'aria.menu': 'Menu',
  'aria.showbar': 'Mostra la barra degli strumenti', 'aria.close': 'Chiudi',

  'stat.state': 'Stato', 'stat.latency': 'Latenza', 'stat.fps': 'FPS ricevuti', 'stat.res': 'Risoluzione', 'stat.host': 'PC',
  'state.connecting': 'Connessione...', 'state.open': 'Connesso', 'state.reconnecting': 'Riconnessione...',
  'state.closed': 'Disconnesso', 'state.ended': 'Sessione chiusa',

  'key.copy': 'Copia', 'key.paste': 'Incolla', 'key.cut': 'Taglia', 'key.all': 'Seleziona tutto', 'key.undo': 'Annulla',
  'key.pgup': 'PgSu', 'key.pgdn': 'PgGiu', 'key.del': 'Canc',
  'key.redo': 'Ripeti', 'key.save': 'Salva', 'key.find': 'Trova', 'key.print': 'Stampa',
  'key.switch': 'Cambia finestra', 'key.closewin': 'Chiudi finestra', 'key.desktop': 'Desktop', 'key.explorer': 'Esplora file',
  'key.run': 'Esegui', 'key.taskmgr': 'Gestione attività', 'key.snip': 'Cattura schermo', 'key.cliphist': 'Cronologia appunti',
  'key.maximize': 'Ingrandisci', 'key.minimize': 'Riduci', 'key.settings': 'Impostazioni',
  'key.newtab': 'Nuova scheda', 'key.closetab': 'Chiudi scheda', 'key.reopentab': 'Riapri scheda', 'key.nexttab': 'Scheda succ.',
  'key.address': 'Barra indirizzi', 'key.reload': 'Ricarica', 'key.menu': 'Menu', 'key.prtsc': 'Stamp',
  'upd.reload': "Ricarica l'app", 'upd.reloadhint': "Scarica di nuovo l'interfaccia dal PC. Vale anche per l'icona sulla schermata Home: non serve rimetterla.",
  'menu.update': 'Aggiornamenti', 'menu.autokb': 'Tastiera automatica sui campi di testo',
  'upd.current': 'Lumen Remote', 'upd.check': 'Controlla aggiornamenti', 'upd.install': 'Aggiorna ora', 'upd.open': 'Apri la pagina del download',
  'upd.available': 'Disponibile la versione {v}', 'upd.available.t': 'Hai la {cur}. L\'aggiornamento richiede circa un minuto e poi l\'app si ricollega da sola.',
  'upd.manual.no_service': 'Hai la {cur}. Per aggiornare scarica il nuovo installer sul PC (Lumen non gira come servizio).',
  'upd.manual.no_venv': 'Hai la {cur}. Per aggiornare scarica il nuovo installer sul PC.',
  'upd.manual.not_windows': 'Hai la {cur}. Aggiorna dal PC.',
  'upd.manual.no_assets': 'Hai la {cur}. Questa versione va installata dal PC con il nuovo installer.',
  'upd.uptodate': 'Lumen Remote è aggiornato', 'upd.uptodate.t': 'Versione {cur}, la più recente.',
  'upd.notconfigured': 'Versione {cur}. Il controllo degli aggiornamenti non è ancora attivo (manca l\'indirizzo del progetto).',
  'upd.offline': 'Versione {cur}. Non riesco a controllare gli aggiornamenti adesso (il PC è offline?).',
  'upd.installing': 'Aggiornamento in corso…', 'upd.installing.t': 'Scarico e verifico la nuova versione sul PC.',
  'upd.toast': 'Disponibile Lumen Remote {v}', 'upd.see': 'Vedi',
  'upd.confirm': 'Aggiornare a {v}?', 'upd.confirm.t': 'Il PC scarica la nuova versione e riavvia Lumen. La connessione si interrompe per qualche secondo.',
  'upd.restarting': 'Aggiornato: Lumen si sta riavviando, mi ricollego da solo…',
  'upd.err.checksum_mismatch': 'Il file scaricato non corrisponde all\'impronta di sicurezza: aggiornamento annullato.',
  'upd.err.pip_failed': 'Installazione non riuscita sul PC. Riprova o usa il nuovo installer.',
  'upd.err.busy': 'C\'è già un aggiornamento in corso.', 'upd.err.no_update': 'Nessun aggiornamento disponibile.',
  'upd.err.generic': 'Aggiornamento non riuscito. Controlla la connessione del PC e riprova.',
  'fs.hint': 'Per lo schermo intero senza la barra di Safari: tocca Condividi → Aggiungi alla schermata Home e apri Lumen da lì.',
  'sas.unsupported': 'Ctrl+Alt+Canc richiede il servizio Lumen Remote installato sul PC. Con l\'avvio normale non è disponibile.',

  'menu.title': 'Menu', 'menu.files': 'File', 'menu.chat': 'Chat', 'menu.power': 'Alimentazione', 'menu.fullscreen': 'Schermo intero',
  'menu.control': 'Controllo', 'menu.sens': 'Sensibilità touchpad', 'menu.longright': 'Pressione lunga = click destro',
  'menu.screen': 'Schermo', 'menu.monitor': 'Monitor', 'menu.quality': 'Qualità', 'menu.advanced': 'Impostazioni avanzate',
  'menu.jpeg': 'Qualità immagine', 'menu.maxw': 'Risoluzione massima', 'menu.audio': 'Audio del PC',
  'menu.clipboard': 'Appunti', 'menu.appearance': 'Aspetto', 'menu.language': 'Lingua', 'menu.theme': 'Tema',
  'menu.session': 'Sessione', 'menu.disconnect': 'Disconnetti', 'menu.logout': 'Esci (logout)',
  'ctl.touchpad': 'Touchpad', 'ctl.direct': 'Tocco diretto',
  'hint.touchpad': 'Un dito muove il cursore, tocca per cliccare, due dita scorrono o fanno click destro.',
  'hint.direct': 'Tocca il punto dove vuoi cliccare. Trascina per spostare, due dita per scorrere.',
  'preset.saver': 'Risparmio', 'preset.balanced': 'Bilanciato', 'preset.max': 'Massima', 'preset.custom': 'Personalizzato',
  'opt.auto': 'Auto', 'theme.dark': 'Scuro', 'theme.light': 'Chiaro',
  'monitor.n': 'Monitor {n}', 'monitor.primary': 'principale',
  'mode.touchpad': 'Modalità touchpad', 'mode.direct': 'Modalità tocco diretto',
  'view.pan.on': 'Sposta la vista: trascina con un dito', 'view.pan.off': 'Controllo normale',
  'fs.unsupported': 'Lo schermo intero non è supportato qui. Aggiungi la pagina alla schermata Home per usarla a tutto schermo.',
  'orient.hint': 'Ruota il telefono per cambiare orientamento.',

  'overlay.connecting': 'Connessione al PC', 'overlay.connecting.t': 'Avvio dello streaming...',
  'overlay.ended': 'Sessione terminata', 'overlay.kicked': 'Il PC ha chiuso la connessione.', 'overlay.server_stop': 'Il servizio sul PC è stato fermato.',
  'overlay.closed': 'Disconnesso', 'overlay.closed.t': 'Hai interrotto la connessione.', 'overlay.reconnect': 'Riconnetti',
  'banner.reconnecting': 'Riconnessione... (tentativo {n})',

  'clip.send': 'Invia appunti al PC', 'clip.get': 'Prendi appunti dal PC',
  'clip.sent': 'Appunti inviati al PC', 'clip.copied': 'Copiato', 'clip.copyfail': 'Copia non riuscita. Seleziona il testo a mano.',
  'clip.pc': 'Appunti del PC aggiornati', 'clip.copy': 'Copia',
  'clip.paste.title': 'Invia appunti al PC', 'clip.paste.hint': 'Incolla qui il testo da inviare (tieni premuto nel campo e scegli Incolla).',
  'clip.paste.send': 'Invia al PC', 'clip.recv.title': 'Appunti del PC', 'clip.recv.hint': 'Questo è il testo copiato sul PC. Premi Copia per averlo sul telefono.',
  'clip.recv.copy': 'Copia sul telefono', 'clip.empty': 'Gli appunti del PC sono vuoti',

  'power.lock': 'Blocca', 'power.sleep': 'Sospendi', 'power.restart': 'Riavvia', 'power.shutdown': 'Spegni', 'power.logoff': 'Esci dall\'account',
  'power.confirm.restart': 'Riavviare il PC?', 'power.confirm.shutdown': 'Spegnere il PC?', 'power.confirm.logoff': 'Uscire dall\'account sul PC?',
  'power.confirm.text': 'Il PC eseguirà l\'azione subito. Il lavoro non salvato potrebbe andare perso.',
  'power.done': 'Comando inviato', 'power.fail': 'Comando non riuscito',
  'dlg.cancel': 'Annulla', 'dlg.ok': 'Conferma',

  'files.upload': 'Carica', 'files.up': 'Cartella superiore', 'files.empty': 'Cartella vuota', 'files.emptyhint': 'Non ci sono file qui. Carica qualcosa dal telefono.',
  'files.folder': 'Cartella', 'files.download': 'Scarica', 'files.items': '{n} elementi',
  'files.outside': 'Questa cartella è fuori dall\'area consentita.', 'files.notfound': 'Cartella non trovata.', 'files.error': 'Impossibile leggere la cartella.',
  'files.exists.title': 'File già presente', 'files.exists.text': '"{name}" esiste già in questa cartella. Sovrascriverlo?', 'files.overwrite': 'Sovrascrivi',
  'files.toolarge': '"{name}" è troppo grande.', 'files.upfail': 'Caricamento di "{name}" non riuscito.', 'files.updone': '"{name}" caricato',
  'files.skipped': 'Saltato', 'files.drive': 'Unità',

  'chat.empty': 'Nessun messaggio. Scrivi qualcosa al PC.', 'chat.ph': 'Scrivi un messaggio', 'chat.send': 'Invia',
  'chat.new': 'Nuovo messaggio dal PC', 'chat.open': 'Apri', 'chat.me': 'Tu', 'chat.host': 'PC',

  'err.generic': 'Errore dal PC', 'toast.offline': 'Non connesso',
  'ver': 'Lumen Remote {v} su {host}',
};

const en = {
  'login.sub': 'Control your PC from here, securely.',
  'login.password': 'Password',
  'login.submit': 'Connect',
  'login.foot': 'Private connection over your Tailscale network',
  'login.bad': 'Wrong password. Try again.',
  'login.wait': 'Too many attempts. Retry in {s} s',
  'login.net': 'Cannot reach the PC. Check your connection.',
  'login.retryin': 'Retry in {s} s',

  'aria.language': 'Change language', 'aria.showpw': 'Show or hide password',
  'aria.status': 'Connection status', 'aria.monitor': 'Switch screen', 'aria.pan': 'Move the view', 'aria.fit': 'Fit to screen',
  'aria.mode': 'Switch control mode', 'aria.keyboard': 'Keyboard', 'aria.menu': 'Menu',
  'aria.showbar': 'Show toolbar', 'aria.close': 'Close',

  'stat.state': 'Status', 'stat.latency': 'Latency', 'stat.fps': 'Received FPS', 'stat.res': 'Resolution', 'stat.host': 'PC',
  'state.connecting': 'Connecting...', 'state.open': 'Connected', 'state.reconnecting': 'Reconnecting...',
  'state.closed': 'Disconnected', 'state.ended': 'Session closed',

  'key.copy': 'Copy', 'key.paste': 'Paste', 'key.cut': 'Cut', 'key.all': 'Select all', 'key.undo': 'Undo',
  'key.pgup': 'PgUp', 'key.pgdn': 'PgDn', 'key.del': 'Del',
  'key.redo': 'Redo', 'key.save': 'Save', 'key.find': 'Find', 'key.print': 'Print',
  'key.switch': 'Switch window', 'key.closewin': 'Close window', 'key.desktop': 'Desktop', 'key.explorer': 'File Explorer',
  'key.run': 'Run', 'key.taskmgr': 'Task Manager', 'key.snip': 'Screenshot', 'key.cliphist': 'Clipboard history',
  'key.maximize': 'Maximize', 'key.minimize': 'Minimize', 'key.settings': 'Settings',
  'key.newtab': 'New tab', 'key.closetab': 'Close tab', 'key.reopentab': 'Reopen tab', 'key.nexttab': 'Next tab',
  'key.address': 'Address bar', 'key.reload': 'Reload', 'key.menu': 'Menu', 'key.prtsc': 'PrtSc',
  'upd.reload': 'Reload the app', 'upd.reloadhint': 'Downloads the interface again from the PC. Also works for the Home Screen icon: no need to add it again.',
  'menu.update': 'Updates', 'menu.autokb': 'Auto-open keyboard on text fields',
  'upd.current': 'Lumen Remote', 'upd.check': 'Check for updates', 'upd.install': 'Update now', 'upd.open': 'Open download page',
  'upd.available': 'Version {v} available', 'upd.available.t': 'You have {cur}. Updating takes about a minute, then the app reconnects by itself.',
  'upd.manual.no_service': 'You have {cur}. To update, download the new installer on the PC (Lumen is not running as a service).',
  'upd.manual.no_venv': 'You have {cur}. To update, download the new installer on the PC.',
  'upd.manual.not_windows': 'You have {cur}. Update from the PC.',
  'upd.manual.no_assets': 'You have {cur}. This version must be installed on the PC with the new installer.',
  'upd.uptodate': 'Lumen Remote is up to date', 'upd.uptodate.t': 'Version {cur}, the latest.',
  'upd.notconfigured': 'Version {cur}. Update checks are not active yet (project address missing).',
  'upd.offline': 'Version {cur}. Cannot check for updates right now (is the PC offline?).',
  'upd.installing': 'Updating…', 'upd.installing.t': 'Downloading and verifying the new version on the PC.',
  'upd.toast': 'Lumen Remote {v} available', 'upd.see': 'View',
  'upd.confirm': 'Update to {v}?', 'upd.confirm.t': 'The PC downloads the new version and restarts Lumen. The connection drops for a few seconds.',
  'upd.restarting': 'Updated: Lumen is restarting, reconnecting by itself…',
  'upd.err.checksum_mismatch': 'The downloaded file does not match its security fingerprint: update cancelled.',
  'upd.err.pip_failed': 'Installation failed on the PC. Try again or use the new installer.',
  'upd.err.busy': 'An update is already running.', 'upd.err.no_update': 'No update available.',
  'upd.err.generic': 'Update failed. Check the PC connection and try again.',
  'fs.hint': 'For full screen without the Safari bar: tap Share → Add to Home Screen and open Lumen from there.',
  'sas.unsupported': 'Ctrl+Alt+Del needs the Lumen Remote service installed on the PC. It is not available in a normal launch.',

  'menu.title': 'Menu', 'menu.files': 'Files', 'menu.chat': 'Chat', 'menu.power': 'Power', 'menu.fullscreen': 'Full screen',
  'menu.control': 'Control', 'menu.sens': 'Touchpad sensitivity', 'menu.longright': 'Long press = right click',
  'menu.screen': 'Display', 'menu.monitor': 'Monitor', 'menu.quality': 'Quality', 'menu.advanced': 'Advanced settings',
  'menu.jpeg': 'Image quality', 'menu.maxw': 'Maximum resolution', 'menu.audio': 'PC audio',
  'menu.clipboard': 'Clipboard', 'menu.appearance': 'Appearance', 'menu.language': 'Language', 'menu.theme': 'Theme',
  'menu.session': 'Session', 'menu.disconnect': 'Disconnect', 'menu.logout': 'Sign out',
  'ctl.touchpad': 'Touchpad', 'ctl.direct': 'Direct touch',
  'hint.touchpad': 'One finger moves the cursor, tap to click, two fingers scroll or right-click.',
  'hint.direct': 'Tap where you want to click. Drag to move things, two fingers to scroll.',
  'preset.saver': 'Saver', 'preset.balanced': 'Balanced', 'preset.max': 'Maximum', 'preset.custom': 'Custom',
  'opt.auto': 'Auto', 'theme.dark': 'Dark', 'theme.light': 'Light',
  'monitor.n': 'Monitor {n}', 'monitor.primary': 'primary',
  'mode.touchpad': 'Touchpad mode', 'mode.direct': 'Direct touch mode',
  'view.pan.on': 'Move view: drag with one finger', 'view.pan.off': 'Normal control',
  'fs.unsupported': 'Full screen is not supported here. Add the page to your Home Screen to use it full screen.',
  'orient.hint': 'Rotate your phone to change orientation.',

  'overlay.connecting': 'Connecting to the PC', 'overlay.connecting.t': 'Starting the stream...',
  'overlay.ended': 'Session ended', 'overlay.kicked': 'The PC closed the connection.', 'overlay.server_stop': 'The service on the PC was stopped.',
  'overlay.closed': 'Disconnected', 'overlay.closed.t': 'You stopped the connection.', 'overlay.reconnect': 'Reconnect',
  'banner.reconnecting': 'Reconnecting... (attempt {n})',

  'clip.send': 'Send clipboard to PC', 'clip.get': 'Get clipboard from PC',
  'clip.sent': 'Clipboard sent to the PC', 'clip.copied': 'Copied', 'clip.copyfail': 'Copy failed. Select the text by hand.',
  'clip.pc': 'PC clipboard updated', 'clip.copy': 'Copy',
  'clip.paste.title': 'Send clipboard to PC', 'clip.paste.hint': 'Paste the text to send here (long-press the field and choose Paste).',
  'clip.paste.send': 'Send to PC', 'clip.recv.title': 'PC clipboard', 'clip.recv.hint': 'This is the text copied on the PC. Press Copy to get it on your phone.',
  'clip.recv.copy': 'Copy to phone', 'clip.empty': 'The PC clipboard is empty',

  'power.lock': 'Lock', 'power.sleep': 'Sleep', 'power.restart': 'Restart', 'power.shutdown': 'Shut down', 'power.logoff': 'Sign out of account',
  'power.confirm.restart': 'Restart the PC?', 'power.confirm.shutdown': 'Shut down the PC?', 'power.confirm.logoff': 'Sign out of the PC account?',
  'power.confirm.text': 'The PC will run this right away. Unsaved work may be lost.',
  'power.done': 'Command sent', 'power.fail': 'Command failed',
  'dlg.cancel': 'Cancel', 'dlg.ok': 'Confirm',

  'files.upload': 'Upload', 'files.up': 'Parent folder', 'files.empty': 'Empty folder', 'files.emptyhint': 'There are no files here. Upload something from your phone.',
  'files.folder': 'Folder', 'files.download': 'Download', 'files.items': '{n} items',
  'files.outside': 'This folder is outside the allowed area.', 'files.notfound': 'Folder not found.', 'files.error': 'Cannot read the folder.',
  'files.exists.title': 'File already exists', 'files.exists.text': '"{name}" already exists in this folder. Overwrite it?', 'files.overwrite': 'Overwrite',
  'files.toolarge': '"{name}" is too large.', 'files.upfail': 'Upload of "{name}" failed.', 'files.updone': '"{name}" uploaded',
  'files.skipped': 'Skipped', 'files.drive': 'Drive',

  'chat.empty': 'No messages yet. Write something to the PC.', 'chat.ph': 'Type a message', 'chat.send': 'Send',
  'chat.new': 'New message from the PC', 'chat.open': 'Open', 'chat.me': 'You', 'chat.host': 'PC',

  'err.generic': 'Error from the PC', 'toast.offline': 'Not connected',
  'ver': 'Lumen Remote {v} on {host}',
};

const dict = { it, en };
let cur = 'en';

export function detectLang() {
  const l = (navigator.language || 'en').toLowerCase();
  return l.startsWith('it') ? 'it' : 'en';
}
export function getLang() { return cur; }

export function t(key, vars) {
  let s = (dict[cur] && dict[cur][key]) ?? dict.en[key] ?? key;
  if (vars) for (const k in vars) s = s.replaceAll('{' + k + '}', vars[k]);
  return s;
}

export function applyI18n(root = document) {
  root.querySelectorAll('[data-i18n]').forEach((e) => { e.textContent = t(e.dataset.i18n); });
  root.querySelectorAll('[data-i18n-aria]').forEach((e) => { e.setAttribute('aria-label', t(e.dataset.i18nAria)); });
  root.querySelectorAll('[data-i18n-ph]').forEach((e) => { e.setAttribute('placeholder', t(e.dataset.i18nPh)); });
}

export function setLang(pref) {
  cur = pref === 'it' || pref === 'en' ? pref : detectLang();
  document.documentElement.lang = cur;
  applyI18n();
  document.dispatchEvent(new CustomEvent('langchange', { detail: cur }));
}
