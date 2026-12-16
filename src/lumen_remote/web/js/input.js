// Gesti touch (touchpad / tocco diretto) e tastiera.
import { haptic, $, $$ } from './ui.js';

const TAP_MS = 280, TAP_SLOP = 10, LONG_MS = 480, DTAP_MS = 320, TWO_TAP_MS = 340;

export class Touch {
  constructor({ stage, view, send, getMode, getSettings, isPan, afterClick }) {
    Object.assign(this, { stage, view, send, getMode, getSettings, isPan, afterClick });
    this.ptrs = new Map();
    this.g = null;
    this.blocked = false;
    this.lastTap = { t: 0, x: 0, y: 0 };
    this.lastTwo = 0;
    this.rightTimer = null;
    this.relAcc = { x: 0, y: 0 }; this.relCarry = { x: 0, y: 0 };
    this.moveTo = null; this.raf = 0;
    this.wheelAcc = { x: 0, y: 0 }; this.wheelT = 0;
    const o = { passive: false };
    stage.addEventListener('pointerdown', (e) => this.down(e), o);
    stage.addEventListener('pointermove', (e) => this.move(e), o);
    stage.addEventListener('pointerup', (e) => this.up(e), o);
    stage.addEventListener('pointercancel', (e) => this.up(e, true), o);
    stage.addEventListener('lostpointercapture', (e) => { if (this.ptrs.has(e.pointerId) && e.pointerType !== 'mouse') this.up(e, true); });
    stage.addEventListener('contextmenu', (e) => e.preventDefault());
    stage.addEventListener('wheel', (e) => this.wheel(e), o);
  }

  /* ---------- invio ---------- */
  click(b = 'left') {
    this.send({ t: 'btn', b, d: true });
    this.send({ t: 'btn', b, d: false });
    haptic(8);
    if (this.afterClick) this.afterClick();
  }
  flush() {
    this.raf = 0;
    if (this.relAcc.x || this.relAcc.y) {
      const dx = Math.trunc(this.relAcc.x), dy = Math.trunc(this.relAcc.y);
      if (dx || dy) {
        this.send({ t: 'rel', dx, dy });
        this.relAcc.x -= dx; this.relAcc.y -= dy;
      }
    }
    if (this.moveTo) { this.send({ t: 'move', x: this.moveTo.x, y: this.moveTo.y }); this.moveTo = null; }
  }
  schedule() { if (!this.raf) this.raf = requestAnimationFrame(() => this.flush()); }
  sendMove(n) { this.moveTo = n; this.schedule(); }
  sendWheel(dx, dy, force) {
    this.wheelAcc.x += dx; this.wheelAcc.y += dy;
    const now = performance.now();
    if (!force && now - this.wheelT < 33) return;
    const a = this.wheelAcc;
    if (Math.abs(a.x) < 0.02 && Math.abs(a.y) < 0.02) return;
    this.send({ t: 'wheel', dx: +a.x.toFixed(2), dy: +a.y.toFixed(2) });
    a.x = 0; a.y = 0; this.wheelT = now;
  }

  /* ---------- eventi ---------- */
  down(e) {
    e.preventDefault();
    if (this.onFirstTouch) this.onFirstTouch();
    if (e.pointerType === 'mouse' && e.button !== 0) {
      const n = this.view.toNorm(e.clientX, e.clientY);
      this.send({ t: 'move', x: n.x, y: n.y });
      this.click(e.button === 2 ? 'right' : 'middle');
      return;
    }
    try { this.stage.setPointerCapture(e.pointerId); } catch { /* evento sintetico */ }
    const p = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, t: e.timeStamp };
    this.ptrs.set(e.pointerId, p);
    if (this.ptrs.size === 1 && !this.blocked) this.startSingle(p);
    else if (this.ptrs.size === 2 && !this.blocked) this.startTwo();
  }

  move(e) {
    const p = this.ptrs.get(e.pointerId);
    if (!p) return;
    e.preventDefault();
    const px = p.x, py = p.y;
    p.x = e.clientX; p.y = e.clientY;
    const g = this.g;
    if (!g) return;
    if (g.type === 's' && g.id === p.id) this.moveSingle(g, p, p.x - px, p.y - py, e.timeStamp);
    else if (g.type === 't') this.moveTwo(g);
  }

  up(e, cancelled) {
    const p = this.ptrs.get(e.pointerId);
    if (!p) return;
    this.ptrs.delete(e.pointerId);
    const g = this.g;
    if (g && g.type === 's' && g.id === p.id) this.endSingle(g, p, e.timeStamp, cancelled);
    else if (g && g.type === 't') this.endTwo(g, e.timeStamp, cancelled);
    if (this.ptrs.size === 0) { this.blocked = false; this.g = null; }
  }

  /* ---------- un dito ---------- */
  startSingle(p) {
    const g = { type: 's', id: p.id, sx: p.x, sy: p.y, t0: p.t, moved: false, fired: false, btn: null, lt: null, last: p.t };
    this.g = g;
    if (this.isPan()) { g.pan = true; return; }
    const mode = this.getMode();
    const lt = this.lastTap;
    if (p.t - lt.t < DTAP_MS && Math.hypot(p.x - lt.x, p.y - lt.y) < 60) {
      // doppio tocco: il secondo tocco tiene premuto il tasto, scorrendo subito dopo si trascina
      g.btn = 'left';
      if (mode === 'direct') {
        const n = this.view.toNorm(p.x, p.y);
        this.send({ t: 'move', x: n.x, y: n.y });
      }
      this.send({ t: 'btn', b: 'left', d: true });
      haptic(10);
    } else if (mode === 'touchpad') {
      if (this.getSettings().longRight) {
        g.lt = setTimeout(() => {
          g.fired = true;
          this.click('right');
          haptic(20);
        }, LONG_MS);
      }
    } else {
      g.lt = setTimeout(() => {
        if (g.moved) return;
        g.fired = true;
        const n = this.view.toNorm(g.sx, g.sy);
        this.send({ t: 'move', x: n.x, y: n.y });
        this.click('right');
        haptic(20);
      }, LONG_MS);
    }
  }

  moveSingle(g, p, dx, dy, ts) {
    if (g.pan) { this.view.panBy(dx, dy); return; }
    const dist = Math.hypot(p.x - g.sx, p.y - g.sy);
    if (!g.moved && dist > TAP_SLOP) {
      g.moved = true;
      clearTimeout(g.lt);
    }
    if (!g.moved && this.getMode() === 'touchpad' && !g.btn) return;
    if (this.getMode() === 'touchpad') {
      const dt = Math.max(1, ts - g.last);
      g.last = ts;
      const v = Math.hypot(dx, dy) / dt; // px/ms
      const sens = this.getSettings().sens;
      const accel = 1 + Math.min(v * 0.8, 2.0);
      const k = sens * accel / this.view.scale;
      this.relAcc.x += dx * k; this.relAcc.y += dy * k;
      this.schedule();
      // il cursore si aggiorna con i messaggi `cur` del PC
      requestAnimationFrame(() => this.view.followCursor());
    } else if (g.btn || this.getMode() === 'direct') {
      this.sendMove(this.view.toNorm(p.x, p.y));
    }
  }

  endSingle(g, p, ts, cancelled) {
    clearTimeout(g.lt);
    if (g.pan) return;
    const mode = this.getMode();
    this.flush();
    if (g.btn) {
      this.send({ t: 'btn', b: g.btn, d: false });
      if (mode === 'direct' && !cancelled) {
        const n = this.view.toNorm(p.x, p.y);
        this.send({ t: 'move', x: n.x, y: n.y });
      }
      if (this.afterClick) this.afterClick();
      this.lastTap = { t: 0, x: 0, y: 0 };
      return;
    }
    if (cancelled || g.fired || g.moved) { this.lastTap = { t: 0, x: 0, y: 0 }; return; }
    if (ts - g.t0 <= TAP_MS + 120) {
      if (mode === 'direct') {
        const n = this.view.toNorm(p.x, p.y);
        this.send({ t: 'move', x: n.x, y: n.y });
      }
      this.click('left');
      this.lastTap = { t: ts, x: p.x, y: p.y };
    }
  }

  /* ---------- due dita ---------- */
  startTwo() {
    const prev = this.g;
    if (prev && prev.type === 's') {
      clearTimeout(prev.lt);
      if (prev.btn) {
        if (prev.moved || prev.fired) { /* trascinamento in corso: lo teniamo */ }
        this.send({ t: 'btn', b: prev.btn, d: false });
      }
    }
    const [a, b] = [...this.ptrs.values()];
    const c = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    const d = Math.hypot(a.x - b.x, a.y - b.y);
    this.g = { type: 't', t0: a.t, d0: d, ld: d, c0: c, lc: c, mode: null, ids: [a.id, b.id], moved: false };
  }

  moveTwo(g) {
    if (this.ptrs.size < 2) return;
    const [a, b] = [...this.ptrs.values()];
    const c = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    const d = Math.hypot(a.x - b.x, a.y - b.y);
    if (!g.mode) {
      const dd = Math.abs(d - g.d0), cm = Math.hypot(c.x - g.c0.x, c.y - g.c0.y);
      if (dd > 16 && dd > cm * 0.8) g.mode = 'pinch';
      else if (cm > 10) g.mode = 'scroll';
      if (g.mode) { g.moved = true; clearTimeout(this.rightTimer); }
    }
    if (g.mode === 'pinch') {
      if (g.ld > 0) this.view.zoomAt(d / g.ld, c.x, c.y);
      this.view.panBy(c.x - g.lc.x, c.y - g.lc.y);
    } else if (g.mode === 'scroll') {
      this.sendWheel(-(c.x - g.lc.x) / 32, -(c.y - g.lc.y) / 32, false);
    }
    g.ld = d; g.lc = c;
  }

  endTwo(g, ts) {
    if (g.ending) return;
    g.ending = true;
    this.blocked = true; // finche' tutte le dita non si alzano
    if (g.mode === 'scroll') this.sendWheel(0, 0, true);
    if (!g.mode && ts - g.t0 < TWO_TAP_MS) {
      if (ts - this.lastTwo < 420) {
        clearTimeout(this.rightTimer);
        this.lastTwo = 0;
        this.view.reset();
        haptic(14);
      } else {
        this.lastTwo = ts;
        if (this.getMode() === 'touchpad') {
          clearTimeout(this.rightTimer);
          this.rightTimer = setTimeout(() => this.click('right'), 280);
        }
      }
    }
  }

  wheel(e) {
    e.preventDefault();
    if (e.ctrlKey) { this.view.zoomAt(Math.exp(-e.deltaY / 200), e.clientX, e.clientY); return; }
    const k = e.deltaMode === 1 ? 1 : 1 / 100;
    this.sendWheel(e.deltaX * k, e.deltaY * k, true);
  }

  cancelAll() {
    clearTimeout(this.g && this.g.lt);
    clearTimeout(this.rightTimer);
    this.ptrs.clear();
    this.g = null;
    this.blocked = false;
  }
}

/* ======================= Tastiera ======================= */
const MODS = ['ControlLeft', 'AltLeft', 'ShiftLeft', 'MetaLeft'];

function charToCode(ch) {
  if (/^[a-z]$/i.test(ch)) return 'Key' + ch.toUpperCase();
  if (/^[0-9]$/.test(ch)) return 'Digit' + ch;
  if (ch === ' ') return 'Space';
  return null;
}

export class Keyboard {
  constructor({ send, features, onToast, onState, canCapture }) {
    Object.assign(this, { send, features, onToast, onState, canCapture });
    this.input = $('#kbd');
    this.bar = $('#keybar');
    this.isOpen = false;
    this.auto = false;         // aperta da sola (campo di testo sul PC) e non dal pulsante
    this.confirmed = false;    // il PC ha confermato un campo di testo (o e' aperta a mano)
    this.serverAware = false;  // il server manda 'textfocus' (servizio aggiornato)
    this.armed = false;        // campo nascosto con il focus ma senza tastiera, pronto ad aprirsi
    this.mods = {};            // code -> 'once' | 'lock'
    this.lastModTap = {};
    this.down = new Set();     // tasti fisici premuti
    this.comp = '';
    this.sentinel = '​';
    this.build();
    this.bind();
  }

  build() {
    const f = $('#fkeys');
    for (let i = 1; i <= 12; i++) {
      const b = document.createElement('button');
      b.className = 'k'; b.type = 'button'; b.dataset.key = 'F' + i; b.textContent = 'F' + i;
      f.appendChild(b);
    }
  }

  bind() {
    const bar = this.bar;
    // non rubare il focus all'input nascosto
    // Solo mousedown: bloccare touchstart/pointerdown su iPhone impedisce di far scorrere la barra con il dito
    // (quasi tutta la barra e' fatta di tasti). mousedown arriva dopo il tocco e basta a non togliere il focus.
    bar.addEventListener('mousedown', (e) => { if (e.target.closest('.k')) e.preventDefault(); });
    bar.addEventListener('click', (e) => {
      const b = e.target.closest('.k');
      if (!b) return;
      haptic(8);
      if (b.dataset.mod) this.tapMod(b.dataset.mod);
      else if (b.dataset.key) this.tapKey(b.dataset.key);
      else if (b.dataset.combo) this.combo(b.dataset.combo.split(','));
      else if (b.dataset.act === 'sas') this.sas();
    });

    const inp = this.input;
    inp.value = this.sentinel;
    inp.addEventListener('beforeinput', (e) => this.beforeInput(e));
    inp.addEventListener('input', (e) => this.onInput(e));
    inp.addEventListener('compositionstart', () => { this.comp = ''; });
    inp.addEventListener('compositionend', () => { this.comp = ''; setTimeout(() => this.reset(), 0); });
    inp.addEventListener('blur', () => { if (this.isOpen) this.close(true); });

    document.addEventListener('keydown', (e) => this.physical(e, true), true);
    document.addEventListener('keyup', (e) => this.physical(e, false), true);
    window.addEventListener('blur', () => this.releaseAll());
    document.addEventListener('visibilitychange', () => { if (document.hidden) this.releaseAll(); });
  }

  reset() { this.input.value = this.sentinel; try { this.input.setSelectionRange(1, 1); } catch { /* ignora */ } }

  open(auto = false) {
    this.isOpen = true;
    this.auto = auto;
    this.confirmed = !auto;
    this.armed = false;
    this.bar.hidden = false;
    requestAnimationFrame(() => this.bar.classList.add('show'));
    this.input.disabled = false;
    this.input.setAttribute('inputmode', 'text');
    this.reset();
    this.input.focus({ preventScroll: true });
    this.onState(true);
  }

  /* Apertura automatica. iOS apre la tastiera solo se focus() parte da un gesto dell'utente, ma il PC
     risponde un attimo dopo il tocco. Quindi al tocco il campo nascosto prende il focus con
     inputmode="none" (nessuna tastiera) e, quando il PC conferma un campo di testo, basta cambiare
     inputmode in "text": la tastiera compare anche se siamo fuori dal gesto. */
  arm() {
    if (this.isOpen || this.armed) return;
    this.input.disabled = false;
    this.input.setAttribute('inputmode', 'none');
    this.reset();
    try { this.input.focus({ preventScroll: true }); } catch { /* ignora */ }
    this.armed = document.activeElement === this.input;
  }

  disarm() {
    if (!this.armed) return;
    this.armed = false;
    this.input.setAttribute('inputmode', 'text');
    if (document.activeElement === this.input) this.input.blur();
  }

  /* Apertura immediata al tocco (dentro il gesto, quindi iOS la mostra subito). Se il PC non conferma un
     campo di testo entro poco, si richiude da sola. */
  tapOpen() {
    if (!this.serverAware) { this.arm(); return; }   // servizio vecchio: nessuna conferma possibile, niente tastiera a ogni tocco
    if (this.isOpen) { clearTimeout(this.pending); return; }
    this.open(true);
    clearTimeout(this.pending);
    this.pending = setTimeout(() => { if (this.isOpen && this.auto) this.close(); }, 1500);
  }

  /* Il PC ha un campo di testo attivo (on) oppure no. */
  textFocus(on) {
    clearTimeout(this.pending);
    if (on) {
      if (this.isOpen) { this.confirmed = true; this.onState(true); return; }
      if (!this.armed) this.arm();           // focus avviato dal PC (mouse, tastiera): prova comunque
      if (this.armed) { this.open(true); this.confirmed = true; this.onState(true); }
    } else if (this.isOpen && this.auto) {
      this.close();
    } else {
      this.disarm();
    }
  }

  close(fromBlur) {
    if (!this.isOpen) return;
    this.isOpen = false;
    this.auto = false;
    this.confirmed = false;
    this.bar.classList.remove('show');
    setTimeout(() => { if (!this.isOpen) this.bar.hidden = true; }, 300);
    if (!fromBlur) this.input.blur();
    this.releaseAll();
    this.onState(false);
  }

  toggle() { this.isOpen ? this.close() : this.open(); }

  /* ----- tasti ----- */
  press(code, d) { this.send({ t: 'key', code, d }); }

  tapKey(code) {
    this.press(code, true);
    this.press(code, false);
    this.consumeMods();
  }

  combo(codes) {
    this.send({ t: 'combo', codes });
    this.consumeMods();
  }

  sas() {
    if (this.features().sas) this.send({ t: 'sas' });
    else this.onToast('sas');
  }

  tapMod(code) {
    const now = performance.now();
    const cur = this.mods[code];
    if (!cur) {
      this.mods[code] = 'once';
      this.press(code, true);
    } else if (cur === 'once' && now - (this.lastModTap[code] || 0) < 450) {
      this.mods[code] = 'lock';
    } else {
      delete this.mods[code];
      this.press(code, false);
    }
    this.lastModTap[code] = now;
    this.paintMods();
  }

  consumeMods() {
    let ch = false;
    for (const c of Object.keys(this.mods)) {
      if (this.mods[c] === 'once') { this.press(c, false); delete this.mods[c]; ch = true; }
    }
    if (ch) this.paintMods();
  }

  paintMods() {
    $$('.k.mod', this.bar).forEach((b) => {
      const m = this.mods[b.dataset.mod];
      b.classList.toggle('on', m === 'once');
      b.classList.toggle('lock', m === 'lock');
      b.setAttribute('aria-pressed', m ? 'true' : 'false');
    });
  }

  releaseAll() {
    this.mods = {};
    this.down.clear();
    this.paintMods();
    this.send({ t: 'releaseall' });
  }

  hasMods() { return Object.keys(this.mods).length > 0; }

  /* ----- testo dalla tastiera del telefono ----- */
  sendText(s) {
    if (!s) return;
    if (this.hasMods() && [...s].length === 1 && charToCode(s)) {
      // con Ctrl/Alt/Win attivi: tasto fisico, cosi' Ctrl+C funziona
      const upper = s !== s.toLowerCase();
      const code = charToCode(s);
      if (upper && !this.mods.ShiftLeft) { this.press('ShiftLeft', true); this.tapKey(code); this.press('ShiftLeft', false); }
      else this.tapKey(code);
      return;
    }
    this.send({ t: 'text', s });
    this.consumeMods();
  }

  beforeInput(e) {
    const type = e.inputType;
    if (e.isComposing || type === 'insertCompositionText') return; // gestito in onInput
    if (type === 'insertText') {
      e.preventDefault();
      this.sendText(e.data);
    } else if (type === 'insertLineBreak' || type === 'insertParagraph') {
      e.preventDefault();
      this.tapKey('Enter');
    } else if (type === 'deleteContentBackward') {
      e.preventDefault();
      this.tapKey('Backspace');
    } else if (type === 'deleteContentForward') {
      e.preventDefault();
      this.tapKey('Delete');
    } else if (type === 'insertFromPaste' || type === 'insertFromDrop') {
      e.preventDefault();
      const s = e.data || (e.dataTransfer && e.dataTransfer.getData('text')) || '';
      if (s) this.send({ t: 'text', s });
    }
  }

  onInput(e) {
    if (e.isComposing || e.inputType === 'insertCompositionText') {
      const now = e.data != null ? e.data : '';
      const old = this.comp;
      let i = 0;
      while (i < old.length && i < now.length && old[i] === now[i]) i++;
      for (let k = 0; k < old.length - i; k++) this.tapKey('Backspace');
      const add = now.slice(i);
      if (add) this.send({ t: 'text', s: add });
      this.comp = now;
      return;
    }
    // fallback: se il valore e' cambiato senza beforeinput utile
    const v = this.input.value.replaceAll(this.sentinel, '');
    if (v) this.send({ t: 'text', s: v });
    this.reset();
  }

  /* ----- tastiera fisica (Bluetooth) ----- */
  physical(e, isDown) {
    if (!this.canCapture()) return;
    const tg = e.target;
    if (tg && tg !== this.input && /^(INPUT|TEXTAREA|SELECT)$/.test(tg.tagName)) return;
    if (!e.code || e.keyCode === 229 || e.isComposing || e.key === 'Unidentified') return;
    if (e.key === 'Escape' && !this.isOpen && document.querySelector('.sheet.open')) return;
    e.preventDefault();
    e.stopPropagation();
    if (isDown) this.down.add(e.code); else this.down.delete(e.code);
    this.send({ t: 'key', code: e.code, d: isDown });
    if (isDown) this.consumeMods();
  }
}
