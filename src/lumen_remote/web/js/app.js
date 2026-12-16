// Lumen Remote - orchestrazione dell'interfaccia.
import { t, setLang, getLang, applyI18n } from './i18n.js';
import { hydrateIcons, icon } from './icons.js';
import { api, Link } from './net.js';
import { View } from './view.js';
import { Touch, Keyboard } from './input.js';
import { Files } from './files.js';
import { AudioOut } from './audio.js';
import {
  $, $$, el, clamp, haptic, toast, copyText, initSheets, openSheet, closeSheet, closeAllSheets, anySheetOpen,
  confirmDialog, setSeg, setSwitch,
} from './ui.js';

/* ------------------------------------------------------------------ */
/* Impostazioni                                                        */
/* ------------------------------------------------------------------ */
const PRESETS = {
  saver: { fps: 8, quality: 35, maxWidth: 960 },
  balanced: { fps: 15, quality: 60, maxWidth: 1600 },
  max: { fps: 30, quality: 85, maxWidth: 2560 },
};
const DEFAULTS = { lang: 'auto', theme: 'dark', mode: 'touchpad', sens: 1.0, longRight: true, autoKb: true, preset: 'balanced', ...PRESETS.balanced };
let S = { ...DEFAULTS };
try { Object.assign(S, JSON.parse(localStorage.getItem('lumen.settings') || '{}')); } catch { /* ignora */ }
const save = () => { try { localStorage.setItem('lumen.settings', JSON.stringify(S)); } catch { /* ignora */ } };

/* ------------------------------------------------------------------ */
/* Stato                                                               */
/* ------------------------------------------------------------------ */
let info = null, hello = null, cfg = {}, features = {}, monitors = [], activeMon = 1;
let link = null, view, touch, kb, files, audio;
let panMode = false, pendingClipGet = false, clipMode = 'send';
let unread = 0, lastRtt = null, lastFps = 0, connState = 'closed', attempt = 0, endReason = null;
const chat = [];

const root = document.documentElement;
const $login = $('#login'), $session = $('#session');

/* ------------------------------------------------------------------ */
/* Tema                                                                */
/* ------------------------------------------------------------------ */
const mq = window.matchMedia('(prefers-color-scheme: dark)');
function applyTheme() {
  const th = S.theme === 'auto' ? (mq.matches ? 'dark' : 'light') : S.theme;
  root.dataset.theme = th;
  const m = document.querySelector('meta[name=theme-color]');
  if (m) m.setAttribute('content', th === 'dark' ? '#0a0b12' : '#eef0f8');
}
mq.addEventListener('change', () => { if (S.theme === 'auto') applyTheme(); });

function applyLang() {
  setLang(S.lang);
  $('#login-lang-label').textContent = getLang() === 'it' ? 'IT' : 'EN';
  if (view) refreshTexts();
}

/* ------------------------------------------------------------------ */
/* Schermate                                                           */
/* ------------------------------------------------------------------ */
function show(which) {
  $login.hidden = which !== 'login';
  $session.hidden = which !== 'session';
  $('#boot').classList.add('gone');
  if (which === 'login') {
    $login.classList.remove('enter'); void $login.offsetWidth; $login.classList.add('enter');
    setTimeout(() => { try { $('#pw').focus({ preventScroll: true }); } catch { /* ignora */ } }, 450);
  }
}

/* ---------------- Login ---------------- */
let retryTimer = null;
function loginMsg(txt, kind) {
  const m = $('#login-msg');
  m.textContent = txt || '';
  m.className = 'msg' + (kind ? ' ' + kind : '');
  if (kind === 'err') { const c = $('#login-form'); c.classList.remove('shake'); void c.offsetWidth; c.classList.add('shake'); }
}
function startCountdown(sec) {
  clearInterval(retryTimer);
  const btn = $('#login-btn');
  let left = Math.max(1, Math.ceil(sec));
  btn.disabled = true;
  const tick = () => {
    if (left <= 0) {
      clearInterval(retryTimer); btn.disabled = false; loginMsg('');
      $('#login-btn-label').textContent = t('login.submit');
      return;
    }
    loginMsg(t('login.wait', { s: left }), 'warn');
    $('#login-btn-label').textContent = t('login.retryin', { s: left });
    left--;
  };
  tick();
  retryTimer = setInterval(tick, 1000);
}

async function doLogin(ev) {
  ev.preventDefault();
  const btn = $('#login-btn');
  if (btn.disabled) return;
  const pw = $('#pw').value;
  if (!pw) return;
  btn.disabled = true; btn.classList.add('busy'); loginMsg('');
  const r = await api('/api/login', { method: 'POST', body: { password: pw } });
  btn.classList.remove('busy');
  if (r.ok) {
    haptic(15);
    // Una navigazione vera dopo l'invio del modulo e' il segnale con cui Safari (iCloud Portachiavi)
    // e Chrome propongono di salvare la password. Al ricaricamento il cookie apre subito la sessione.
    location.replace(location.pathname + '?login=1');
  } else if (r.status === 429) {
    haptic([30, 40, 30]);
    startCountdown((r.data && r.data.retry_after) || 30);
  } else if (r.status === 401) {
    haptic([30, 40, 30]);
    btn.disabled = false;
    loginMsg(t('login.bad'), 'err');
    $('#pw').select();
  } else {
    btn.disabled = false;
    loginMsg(t('login.net'), 'err');
  }
}

/* ---------------- Avvio sessione ---------------- */
async function startSession() {
  show('session');
  const r = await api('/api/info');
  if (r.status === 401) return toLogin();
  info = r.data || {};
  if (!bootVersion) bootVersion = info.version;
  features = info.features || {};
  monitors = info.monitors || [];
  applyFeatures();
  renderMonitors();
  $('#st-host').textContent = info.hostname || '-';
  refreshTexts();
  view.resetFrame();
  chat.length = 0; renderChat(); unread = 0; updateBadges();
  files.loaded = false; files.path = '';

  if (link) link.close();
  link = new Link();
  link.on('state', (s, n) => { connState = s; attempt = n || 0; if (s === 'open') endReason = null; updateState(); });
  link.on('authlost', toLogin);
  link.on('hello', onHello);
  link.on('cfg', (m) => { cfg = { ...cfg, ...m.cfg }; syncCfg(); });
  link.on('monitors', (m) => { monitors = m.list || monitors; activeMon = m.active ?? activeMon; renderMonitors(); });
  link.on('frame', (f) => {
    view.pushFrame(f, (seq) => link.send({ t: 'ack', seq }));
    $('#st-res').textContent = `${f.w}x${f.h}`;
    activeMon = f.monitor || activeMon;
  });
  link.on('cur', (m) => { view.setCursor(m.x, m.y, m.vis); if (S.mode === 'touchpad') view.followCursor(); });
  link.on('clip', onClip);
  link.on('textfocus', (m) => { if (kb) kb.serverAware = true; if (S.autoKb && kb && !$session.hidden) kb.textFocus(!!m.on); });
  link.on('chat', (m) => addChat(m.text, m.from === 'host' ? 'host' : 'me', true));
  link.on('error', (m) => {
    if (m.code === 'sas_unsupported') toast(t('sas.unsupported'), { duration: 6500 });
    else toast(m.message || t('err.generic'), { kind: 'err' });
  });
  link.on('bye', (m) => { endReason = m.reason || 'kicked'; });
  link.on('audio', (a) => audio.push(a));
  link.on('stats', (s) => { lastRtt = s.rtt; lastFps = s.fps; updateStats(); });
  link.connect();
  checkUpdate();
}

function onHello(m) {
  // il PC e' stato aggiornato: ricarica l'interfaccia per avere la versione nuova
  if (bootVersion && m.version && m.version !== bootVersion) { location.reload(); return; }
  hello = m;
  features = m.features || features;
  monitors = m.monitors || monitors;
  activeMon = m.active ?? activeMon;
  cfg = { ...(m.cfg || {}) };
  applyFeatures();
  renderMonitors();
  syncCfg();
  $('#st-host').textContent = m.hostname || '-';
  refreshTexts();
  // applica le preferenze salvate sul telefono
  const want = { fps: S.fps, quality: S.quality, maxWidth: S.maxWidth };
  const diff = {};
  for (const k in want) if (cfg[k] !== want[k]) diff[k] = want[k];
  if (Object.keys(diff).length) link.send({ t: 'cfg', ...diff });
}

async function toLogin() {
  if (link) link.close();
  closeAllSheets();
  kb.close();
  show('login');
}

/* ------------------------------------------------------------------ */
/* Stato connessione, overlay, indicatori                              */
/* ------------------------------------------------------------------ */
function updateState() {
  const ov = $('#overlay'), ban = $('#banner');
  const hasFrame = view.hasFrame;
  let ovShow = false, banShow = false;
  const set = (spin, ic, title, text, btn) => {
    $('#overlay-spin').hidden = !spin;
    $('#overlay-icon').hidden = !ic;
    if (ic) { $('#overlay-icon').dataset.i = ic; $('#overlay-icon').dataset.done = ''; hydrateIcons($('#overlay')); }
    $('#overlay-title').textContent = title;
    $('#overlay-text').textContent = text || '';
    const b = $('#overlay-btn');
    b.hidden = !btn; if (btn) b.textContent = btn;
  };
  if (connState === 'connecting' || (connState === 'open' && !hasFrame) || (connState === 'reconnecting' && !hasFrame)) {
    ovShow = true;
    set(true, null, connState === 'reconnecting' ? t('state.reconnecting') : t('overlay.connecting'), t('overlay.connecting.t'));
  } else if (connState === 'reconnecting') {
    banShow = true;
    $('#banner-text').textContent = t('banner.reconnecting', { n: attempt });
  } else if (connState === 'ended') {
    ovShow = true;
    set(false, 'plug', t('overlay.ended'), t(endReason === 'server_stop' ? 'overlay.server_stop' : 'overlay.kicked'), t('overlay.reconnect'));
  } else if (connState === 'closed') {
    ovShow = true;
    set(false, 'plug', t('overlay.closed'), t('overlay.closed.t'), t('overlay.reconnect'));
  }
  ov.hidden = !ovShow;
  ban.hidden = !banShow;
  ov.classList.toggle('show', ovShow);
  ban.classList.toggle('show', banShow);
  if (ovShow || banShow) showBar(true);
  updateStats();
}

function updateStats() {
  const dot = $('#chip-dot');
  const live = connState === 'open';
  let cls = 'dot';
  if (!live) cls += connState === 'reconnecting' || connState === 'connecting' ? ' wait' : ' off';
  else if (lastRtt == null) cls += ' wait';
  else cls += lastRtt < 90 ? ' good' : lastRtt < 220 ? ' mid' : ' bad';
  dot.className = cls;
  $('#chip-text').textContent = live && lastRtt != null ? `${lastRtt} ms` : connState === 'reconnecting' ? '...' : '--';
  $('#st-state').textContent = t('state.' + connState);
  $('#st-lat').textContent = live && lastRtt != null ? `${lastRtt} ms` : '-';
  $('#st-fps').textContent = live ? String(lastFps) : '-';
}

function refreshTexts() {
  updateState();
  if (info || hello) $('#version').textContent = t('ver', { v: (hello || info).version || '', host: (hello || info).hostname || '' });
  renderMonitors();
  syncCfg();
  syncSettingsUi();
  renderChat();
  renderUpdate();
}

/* ------------------------------------------------------------------ */
/* Barra degli strumenti: auto-nascondi                                */
/* ------------------------------------------------------------------ */
let barTimer = null;
function barPinned() {
  return anySheetOpen() || !$('#chip-panel').hidden || !$('#overlay').hidden || !$('#banner').hidden;
}
function showBar(restartOnly) {
  $session.classList.remove('bar-hidden');
  clearTimeout(barTimer);
  barTimer = setTimeout(hideBar, 4500);
  if (restartOnly) return;
}
function hideBar() {
  if (barPinned()) { barTimer = setTimeout(hideBar, 2000); return; }
  $session.classList.add('bar-hidden');
  setChipPanel(false);
}
function setChipPanel(open) {
  const p = $('#chip-panel');
  p.hidden = !open;
  $('#chip').setAttribute('aria-expanded', open ? 'true' : 'false');
  requestAnimationFrame(() => p.classList.toggle('show', open));
}

/* ------------------------------------------------------------------ */
/* Impostazioni UI                                                     */
/* ------------------------------------------------------------------ */
function matchPreset() {
  for (const k in PRESETS) {
    const p = PRESETS[k];
    if (p.fps === S.fps && p.quality === S.quality && p.maxWidth === S.maxWidth) return k;
  }
  return 'custom';
}

function syncSettingsUi() {
  $$('[data-seg]').forEach((seg) => {
    const k = seg.dataset.seg;
    setSeg(seg, k === 'preset' ? matchPreset() : S[k]);
  });
  $$('[data-range]').forEach((r) => {
    const k = r.dataset.range;
    r.value = S[k];
    r.style.setProperty('--p', ((r.value - r.min) / (r.max - r.min) * 100) + '%');
    const o = $('#o-' + k);
    if (o) o.textContent = k === 'sens' ? Number(S[k]).toFixed(1) + 'x' : k === 'quality' ? S[k] + '%' : k === 'maxWidth' ? S[k] + ' px' : String(S[k]);
  });
  $('[data-switch=longRight]').setAttribute('aria-checked', S.longRight ? 'true' : 'false');
  $('[data-switch=autoKb]').setAttribute('aria-checked', S.autoKb ? 'true' : 'false');
  $('#mode-hint').textContent = t('hint.' + S.mode);
  const mi = $('#mode-icon');
  mi.dataset.i = S.mode === 'touchpad' ? 'touchpad' : 'touch'; mi.dataset.done = '';
  hydrateIcons($('#btn-mode'));
}

function syncCfg() {
  // riflette cfg del server su slider (se diversa) e audio
  const adv = ['fps', 'quality', 'maxWidth'];
  adv.forEach((k) => { if (cfg[k] != null && cfg[k] !== S[k] && !sliderBusy) S[k] = cfg[k]; });
  S.preset = matchPreset();
  setSwitch($('[data-switch=audio]'), !!cfg.audio);
  syncSettingsUi();
}
let sliderBusy = false;

function applyFeatures() {
  $('#audio-line').hidden = features.audio === false;
  $('#clip-wrap').hidden = features.clipboard === false;
  $('#tile-files').hidden = features.files === false;
  $('#tile-power').hidden = features.power === false;
  $('#tile-full').hidden = !document.fullscreenEnabled && !document.webkitFullscreenEnabled;
  const tiles = $$('.tile').filter((x) => !x.hidden).length;
  $('.tiles').style.setProperty('--n', String(tiles));
}

function renderMonitors() {
  const wrap = $('#monitors-wrap'), box = $('#monitors');
  box.innerHTML = '';
  wrap.hidden = monitors.length < 2;
  const mb = $('#btn-monitor');
  if (mb) {
    mb.hidden = monitors.length < 2;
    const idx = Math.max(0, monitors.findIndex((m) => m.id === activeMon));
    $('#mon-n').textContent = String(idx + 1);
  }
  monitors.forEach((m, i) => {
    const b = el('button', 'chip' + (m.id === activeMon ? ' on' : ''));
    b.type = 'button';
    b.innerHTML = icon('monitor');
    const lab = el('span', '', t('monitor.n', { n: i + 1 }));
    const sub = el('small', '', `${m.width}x${m.height}${m.primary ? ' · ' + t('monitor.primary') : ''}`);
    b.append(lab, sub);
    b.addEventListener('click', () => { haptic(8); link && link.send({ t: 'cfg', monitor: m.id }); activeMon = m.id; renderMonitors(); });
    box.appendChild(b);
  });
}

function nextMonitor() {
  if (monitors.length < 2 || !link) return;
  const i = Math.max(0, monitors.findIndex((m) => m.id === activeMon));
  const m = monitors[(i + 1) % monitors.length];
  haptic(8);
  link.send({ t: 'cfg', monitor: m.id });
  activeMon = m.id; renderMonitors();
  toast(t('monitor.n', { n: monitors.indexOf(m) + 1 }) + ` · ${m.width}x${m.height}`, { duration: 1500 });
}

let cfgTimer = null;
function sendCfgSoon(partial) {
  clearTimeout(cfgTimer);
  sliderBusy = true;
  cfgTimer = setTimeout(() => { if (link) link.send({ t: 'cfg', ...partial }); sliderBusy = false; }, 220);
}

function bindSettings() {
  $$('[data-seg]').forEach((seg) => seg.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-v]');
    if (!b) return;
    haptic(8);
    const k = seg.dataset.seg, v = b.dataset.v;
    if (k === 'preset') {
      const p = PRESETS[v];
      Object.assign(S, p, { preset: v });
      save(); syncSettingsUi();
      link && link.send({ t: 'cfg', ...p });
      return;
    }
    S[k] = v; save();
    if (k === 'lang') applyLang();
    if (k === 'theme') applyTheme();
    syncSettingsUi();
    if (k === 'mode') toast(t('mode.' + v), { duration: 1500 });
  }));

  $$('[data-range]').forEach((r) => r.addEventListener('input', () => {
    const k = r.dataset.range;
    S[k] = k === 'sens' ? parseFloat(r.value) : parseInt(r.value, 10);
    save(); syncSettingsUi();
    if (k !== 'sens') sendCfgSoon({ [k]: S[k] });
  }));

  $('[data-switch=longRight]').addEventListener('click', () => { S.longRight = !S.longRight; save(); haptic(8); syncSettingsUi(); });
  $('[data-switch=autoKb]').addEventListener('click', () => { S.autoKb = !S.autoKb; save(); haptic(8); syncSettingsUi(); if (!S.autoKb && kb) kb.disarm(); });
  $('[data-switch=audio]').addEventListener('click', async () => {
    const on = $('[data-switch=audio]').getAttribute('aria-checked') !== 'true';
    haptic(8);
    setSwitch($('[data-switch=audio]'), on);
    if (on) await audio.enable(); else audio.disable();
    link && link.send({ t: 'cfg', audio: on });
  });
  $('#adv-toggle').addEventListener('click', () => {
    const open = $('#adv').hidden;
    $('#adv').hidden = !open;
    $('#adv-toggle').setAttribute('aria-expanded', open ? 'true' : 'false');
  });
}

/* ------------------------------------------------------------------ */
/* Appunti                                                             */
/* ------------------------------------------------------------------ */
function openClipDialog(mode, text = '') {
  clipMode = mode;
  const ta = $('#clip-text');
  $('#t-clip').textContent = t(mode === 'send' ? 'clip.paste.title' : 'clip.recv.title');
  $('#clip-hint').textContent = t(mode === 'send' ? 'clip.paste.hint' : 'clip.recv.hint');
  $('#clip-action').textContent = t(mode === 'send' ? 'clip.paste.send' : 'clip.recv.copy');
  ta.readOnly = mode !== 'send';
  ta.value = text;
  openSheet('sheet-clip');
  if (mode === 'recv') setTimeout(() => { ta.focus({ preventScroll: true }); ta.select(); }, 350);
}

async function clipSend() {
  closeAllSheets();
  if (navigator.clipboard && navigator.clipboard.readText && window.isSecureContext) {
    try {
      const s = await navigator.clipboard.readText();
      if (s) { link.send({ t: 'clip', text: s }); toast(t('clip.sent'), { kind: 'ok' }); return; }
    } catch { /* permesso negato: finestra manuale */ }
  }
  openClipDialog('send');
}

function clipGet() {
  closeAllSheets();
  if (!link || !link.send({ t: 'clipget' })) return toast(t('toast.offline'));
  pendingClipGet = true;
}

async function onClip(m) {
  const text = m.text || '';
  if (pendingClipGet) {
    pendingClipGet = false;
    if (!text) return toast(t('clip.empty'));
    if (window.isSecureContext && await copyText(text)) return toast(t('clip.copied'), { kind: 'ok' });
    return openClipDialog('recv', text);
  }
  toast(t('clip.pc'), {
    label: t('clip.copy'), duration: 6000,
    action: async () => { if (!(await copyText(text))) openClipDialog('recv', text); else toast(t('clip.copied'), { kind: 'ok' }); },
  });
}

function bindClip() {
  $('#clip-send').addEventListener('click', clipSend);
  $('#clip-get').addEventListener('click', clipGet);
  $('#clip-action').addEventListener('click', async () => {
    const ta = $('#clip-text');
    if (clipMode === 'send') {
      const s = ta.value;
      if (!s) return;
      link.send({ t: 'clip', text: s });
      closeSheet('sheet-clip');
      toast(t('clip.sent'), { kind: 'ok' });
    } else {
      const ok = await copyText(ta.value, ta);
      toast(ok ? t('clip.copied') : t('clip.copyfail'), { kind: ok ? 'ok' : 'err' });
      if (ok) closeSheet('sheet-clip');
    }
  });
}

/* ------------------------------------------------------------------ */
/* Chat                                                                */
/* ------------------------------------------------------------------ */
function addChat(text, from, incoming) {
  chat.push({ text, from, ts: new Date() });
  renderChat();
  if (incoming && !$('#sheet-chat').classList.contains('open')) {
    unread++; updateBadges();
    haptic(15);
    toast(`${t('chat.host')}: ${text}`, { label: t('chat.open'), action: () => openSheet('sheet-chat') });
  }
}
function renderChat() {
  const box = $('#chat-list');
  [...box.querySelectorAll('.bub')].forEach((n) => n.remove());
  $('#chat-empty').hidden = chat.length > 0;
  chat.forEach((c) => {
    const b = el('div', 'bub ' + (c.from === 'host' ? 'in' : 'out'));
    b.appendChild(el('span', 'bub-t', c.text));
    b.appendChild(el('time', 'bub-time', c.ts.toLocaleTimeString(document.documentElement.lang, { hour: '2-digit', minute: '2-digit' })));
    box.appendChild(b);
  });
  box.scrollTop = box.scrollHeight;
}
function updateBadges() {
  $('#chat-badge').hidden = unread === 0;
  $('#chat-badge').textContent = unread > 9 ? '9+' : String(unread);
  $('#menu-badge').hidden = unread === 0 && !(upd && upd.available);
}

/* ------------------------------------------------------------------ */
/* Aggiornamenti                                                       */
/* ------------------------------------------------------------------ */
let upd = null, updating = false, bootVersion = null;

function renderUpdate() {
  const title = $('#upd-title'), text = $('#upd-text');
  const inst = $('#upd-install'), open = $('#upd-open');
  inst.hidden = true; open.hidden = true; $('#upd-dot').hidden = true;
  if (updating) {
    title.textContent = t('upd.installing'); text.textContent = t('upd.installing.t');
  } else if (!upd) {
    title.textContent = t('upd.current'); text.textContent = '';
  } else if (upd.available) {
    $('#upd-dot').hidden = false;
    title.textContent = t('upd.available', { v: upd.latest });
    text.textContent = upd.canInstall ? t('upd.available.t', { cur: upd.current })
      : t('upd.manual.' + (upd.reason || 'no_service'), { cur: upd.current });
    inst.hidden = !upd.canInstall;
    open.hidden = upd.canInstall || !upd.url;
  } else if (!upd.configured) {
    title.textContent = t('upd.current'); text.textContent = t('upd.notconfigured', { cur: upd.current });
  } else if (upd.error && !upd.latest) {
    title.textContent = t('upd.current'); text.textContent = t('upd.offline', { cur: upd.current });
  } else {
    title.textContent = t('upd.uptodate'); text.textContent = t('upd.uptodate.t', { cur: upd.current });
  }
  updateBadges();
}

async function checkUpdate(force = false) {
  const r = await api('/api/update' + (force ? '?force=1' : ''));
  if (r.ok && r.data) {
    const was = upd && upd.available;
    upd = r.data;
    if (upd.available && !was && !force) toast(t('upd.toast', { v: upd.latest }), { duration: 5000, label: t('upd.see'), action: () => openSheet('sheet-menu') });
  }
  renderUpdate();
  return r.ok;
}

function bindUpdate() {
  $('#app-reload').addEventListener('click', async () => {
    haptic(8);
    try {
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map((r) => r.unregister()));
      const ks = await caches.keys();
      await Promise.all(ks.map((k) => caches.delete(k)));
    } catch { /* senza service worker si ricarica e basta */ }
    location.reload();
  });
  $('#upd-check').addEventListener('click', async () => {
    haptic(8);
    const b = $('#upd-check'); b.disabled = true; b.classList.add('busy');
    const ok = await checkUpdate(true);
    b.disabled = false; b.classList.remove('busy');
    if (ok && upd && !upd.available) toast(t('upd.uptodate'), { duration: 1800 });
  });
  $('#upd-open').addEventListener('click', () => { if (upd && upd.url) window.open(upd.url, '_blank', 'noopener'); });
  $('#upd-install').addEventListener('click', async () => {
    if (!upd || !upd.canInstall || updating) return;
    const ok = await confirmDialog({ title: t('upd.confirm', { v: upd.latest }), message: t('upd.confirm.t'), ok: t('upd.install') });
    if (!ok) return;
    haptic(12);
    updating = true; renderUpdate();
    const r = await api('/api/update', { method: 'POST' });
    if (r.ok) {
      closeAllSheets();
      toast(t('upd.restarting'), { duration: 8000 });
      // la pagina si ricarica da sola quando il PC risponde con la nuova versione (vedi onHello)
    } else {
      updating = false; renderUpdate();
      const code = (r.data && r.data.error) || 'download_failed';
      toast(t('upd.err.' + code) !== 'upd.err.' + code ? t('upd.err.' + code) : t('upd.err.generic'), { kind: 'err', duration: 6000 });
    }
  });
}

/* ------------------------------------------------------------------ */
/* Alimentazione                                                       */
/* ------------------------------------------------------------------ */
function bindPower() {
  $$('[data-power]').forEach((b) => b.addEventListener('click', async () => {
    const a = b.dataset.power;
    if (['restart', 'shutdown', 'logoff'].includes(a)) {
      const ok = await confirmDialog({ title: t('power.confirm.' + a), message: t('power.confirm.text'), ok: t('power.' + a), danger: true });
      if (!ok) return;
    }
    haptic(12);
    const r = await api('/api/power', { method: 'POST', body: { action: a } });
    closeAllSheets();
    toast(r.ok ? t('power.done') : t('power.fail'), { kind: r.ok ? 'ok' : 'err' });
  }));
}

/* ------------------------------------------------------------------ */
/* Inizializzazione                                                    */
/* ------------------------------------------------------------------ */
function toggleFullscreen() {
  const d = document, de = d.documentElement;
  const req = de.requestFullscreen || de.webkitRequestFullscreen;
  if (!req) return toast(t('fs.unsupported'), { duration: 5500 });
  if (d.fullscreenElement || d.webkitFullscreenElement) (d.exitFullscreen || d.webkitExitFullscreen).call(d);
  else { const p = req.call(de); if (p && p.catch) p.catch(() => toast(t('fs.unsupported'), { duration: 5500 })); }
  closeAllSheets();
}

function updateViewUi(v) {
  const z = v.zoomed;
  $('#btn-fit').hidden = !z;
  $('#btn-pan').hidden = !z;
  if (!z && panMode) setPan(false);
}
function setPan(on) {
  panMode = on;
  $('#btn-pan').classList.toggle('on', on);
  $('#btn-pan').setAttribute('aria-pressed', on ? 'true' : 'false');
  $session.classList.toggle('panning', on);
}

/* quanto copre in basso la tastiera di iOS + la barra tasti (solo se stiamo scrivendo davvero) */
function syncKbCover() {
  const writing = kb && kb.isOpen && kb.confirmed;
  const inset = parseFloat(root.style.getPropertyValue('--kb')) || 0;
  const bar = $('#keybar');
  view && view.setCover(writing ? inset + (bar && !bar.hidden ? bar.offsetHeight : 0) + 6 + 14 : 0);
}

function trackKeyboardInset() {
  const vv = window.visualViewport;
  if (!vv) return;
  const f = () => {
    const inset = Math.max(0, window.innerHeight - vv.height - vv.offsetTop);
    root.style.setProperty('--kb', inset + 'px');
    syncKbCover();
  };
  vv.addEventListener('resize', f);
  vv.addEventListener('scroll', f);
  f();
}

function init() {
  applyTheme();
  hydrateIcons();
  applyLang();
  initSheets();

  view = new View({
    stage: $('#stage'), world: $('#world'), canvas: $('#screen'), cursor: $('#cursor'),
    onChange: updateViewUi, onFirstFrame: () => { updateState(); showBar(); },
  });
  audio = new AudioOut();
  files = new Files({});
  $('#tile-files').addEventListener('click', () => files.open());

  touch = new Touch({
    stage: $('#stage'), view,
    send: (m) => link && link.send(m),
    getMode: () => S.mode,
    getSettings: () => S,
    isPan: () => panMode,
    afterClick: () => kb && kb.consumeMods(),
  });
  kb = new Keyboard({
    send: (m) => link && link.send(m),
    features: () => features,
    onToast: (w) => { if (w === 'sas') toast(t('sas.unsupported'), { duration: 6500 }); },
    onState: (open) => { syncKbCover(); $('#btn-kbd').setAttribute('aria-pressed', open ? 'true' : 'false'); $('#btn-kbd').classList.toggle('on', open); root.classList.toggle('kb-open', open); },
    canCapture: () => !$session.hidden && !anySheetOpen() && $('#overlay').hidden,
  });

  /* iPhone in orizzontale dentro Safari: la barra del browser non si puo' nascondere da una pagina (su iPhone
     lo schermo intero vale solo per i video). Dalla schermata Home l'app si apre a tutto schermo: lo diciamo. */
  const fsHint = () => {
    const ios = /iPhone|iPod/.test(navigator.userAgent), standalone = navigator.standalone || matchMedia('(display-mode: standalone)').matches;
    if (!ios || standalone || $session.hidden || !matchMedia('(orientation: landscape)').matches) return;
    const n = +(localStorage.getItem('lumen.fsHint') || 0);
    if (n >= 3 || sessionStorage.getItem('lumen.fsHint')) return;
    localStorage.setItem('lumen.fsHint', String(n + 1)); sessionStorage.setItem('lumen.fsHint', '1');
    toast(t('fs.hint'), { duration: 9000 });
  };
  matchMedia('(orientation: landscape)').addEventListener('change', () => setTimeout(fsHint, 400));

  $('#btn-monitor').addEventListener('click', nextMonitor);

  /* tastiera automatica: il campo nascosto prende il focus al tocco (gesto valido per iOS) */
  let tapDown = null;
  $('#stage').addEventListener('pointerdown', (e) => { tapDown = { x: e.clientX, y: e.clientY, t: Date.now() }; });
  $('#stage').addEventListener('pointerup', (e) => {
    if (!S.autoKb || !kb) return;
    const isTap = tapDown && Math.hypot(e.clientX - tapDown.x, e.clientY - tapDown.y) < 10 && Date.now() - tapDown.t < 400;
    if (e.pointerType !== 'mouse') { if (isTap) kb.tapOpen(); else kb.arm(); }
    setTimeout(() => link && link.send({ t: 'focuscheck' }), 120); // dopo il click inviato al PC
  });
  $('#stage').addEventListener('click', () => { if (S.autoKb && kb) kb.arm(); });

  /* login */
  $('#login-form').addEventListener('submit', doLogin);
  $('#pw-toggle').addEventListener('click', () => {
    const pw = $('#pw'), show = pw.type === 'password';
    pw.type = show ? 'text' : 'password';
    const ic = $('#pw-toggle svg'); ic.dataset.i = show ? 'eyeoff' : 'eye'; ic.dataset.done = ''; hydrateIcons($('#pw-toggle'));
  });
  $('#login-lang').addEventListener('click', () => {
    S.lang = getLang() === 'it' ? 'en' : 'it'; save(); applyLang();
  });

  /* barra */
  const tb = $('#toolbar');
  tb.addEventListener('pointerdown', (e) => { showBar(); if (kb.isOpen && e.target.closest('button') && !e.target.closest('#btn-kbd')) e.preventDefault(); });
  $('#handle').addEventListener('click', () => { haptic(6); showBar(); });
  $('#chip').addEventListener('click', () => setChipPanel($('#chip-panel').hidden));
  $('#btn-menu').addEventListener('click', () => { haptic(8); openSheet('sheet-menu'); });
  $('#btn-kbd').addEventListener('click', () => { haptic(8); kb.toggle(); });
  $('#btn-fit').addEventListener('click', () => { haptic(8); view.reset(); });
  $('#btn-pan').addEventListener('click', () => { haptic(8); setPan(!panMode); toast(t(panMode ? 'view.pan.on' : 'view.pan.off'), { duration: 1500 }); });
  $('#btn-mode').addEventListener('click', () => {
    haptic(10);
    S.mode = S.mode === 'touchpad' ? 'direct' : 'touchpad'; save(); syncSettingsUi();
    toast(t('mode.' + S.mode), { duration: 1500 });
  });
  $('#tile-full').addEventListener('click', toggleFullscreen);
  $('#overlay-btn').addEventListener('click', () => { if (link) { link.attempt = 0; link.connect(); } });
  $('#btn-disconnect').addEventListener('click', () => { closeAllSheets(); kb.close(); link && link.close(); });
  $('#btn-logout').addEventListener('click', async () => {
    await api('/api/logout', { method: 'POST' });
    toLogin();
  });
  $('#chat-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const i = $('#chat-input'), s = i.value.trim();
    if (!s) return;
    if (link && link.send({ t: 'chat', text: s })) { addChat(s, 'me'); i.value = ''; haptic(6); }
    else toast(t('toast.offline'));
  });
  $('#sheet-chat').addEventListener('transitionend', () => {});
  document.addEventListener('langchange', () => {});

  bindSettings(); bindClip(); bindPower(); bindUpdate();
  initSheetsHook();
  trackKeyboardInset();
  syncSettingsUi();
  window.addEventListener('pagehide', () => { try { kb.releaseAll(); } catch { /* ignora */ } });
  window.addEventListener('orientationchange', () => setTimeout(() => { view.measure(); view.apply(); }, 250));
  window.__lumen = { get view() { return view; }, get link() { return link; }, S };

  if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  }
  boot();
}

function initSheetsHook() {
  // quando si apre la chat azzera i non letti; chiude il pannello della barra
  const obs = new MutationObserver(() => {
    if ($('#sheet-chat').classList.contains('open') && unread) { unread = 0; updateBadges(); }
    showBar(true);
  });
  $$('.sheet').forEach((s) => obs.observe(s, { attributes: true, attributeFilter: ['class'] }));
}

async function boot() {
  if (location.search) history.replaceState(null, '', location.pathname);
  const r = await api('/api/session');
  if (r.status === 200) startSession(); else show('login');
}

init();
