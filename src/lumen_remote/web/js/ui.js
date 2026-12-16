// Helper UI: toast, bottom sheet, dialog di conferma, copia testo, vibrazione.
import { t } from './i18n.js';

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

export function haptic(ms = 10) {
  try { if (navigator.vibrate && (!navigator.userActivation || navigator.userActivation.hasBeenActive)) navigator.vibrate(ms); } catch { /* ignora */ }
}

export function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

/* ---------- Toast ---------- */
export function toast(msg, { action, label, duration = 3400, kind = '' } = {}) {
  const host = $('#toasts');
  const n = el('div', 'toast glass ' + kind);
  n.appendChild(el('span', 'toast-msg', msg));
  let done = false;
  const dismiss = () => {
    if (done) return;
    done = true;
    n.classList.remove('in');
    n.classList.add('out');
    setTimeout(() => n.remove(), 320);
  };
  if (action) {
    const b = el('button', 'toast-act', label || 'OK');
    b.type = 'button';
    b.addEventListener('click', () => { try { action(); } finally { dismiss(); } });
    n.appendChild(b);
  }
  while (host.children.length > 2) host.firstChild.remove();
  host.appendChild(n);
  requestAnimationFrame(() => requestAnimationFrame(() => n.classList.add('in')));
  if (duration) setTimeout(dismiss, duration);
  return { dismiss };
}

/* ---------- Copia testo (clipboard API o execCommand) ---------- */
export async function copyText(text, sourceEl) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch { /* fallback */ }
  try {
    let ta = sourceEl;
    let temp = false;
    if (!ta) {
      ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.cssText = 'position:fixed;left:0;top:0;opacity:0;font-size:16px';
      document.body.appendChild(ta);
      temp = true;
    }
    ta.focus({ preventScroll: true });
    ta.select();
    ta.setSelectionRange(0, ta.value.length);
    const ok = document.execCommand('copy');
    if (temp) ta.remove();
    return ok;
  } catch { return false; }
}

/* ---------- Bottom sheet ---------- */
const stack = [];
let onSheetChange = () => {};

export function anySheetOpen() { return stack.length > 0 || !$('#dialog').hidden; }

export function openSheet(id) {
  const s = document.getElementById(id);
  if (!s || stack.includes(id)) return;
  // un solo pannello alla volta: chiude gli altri
  [...stack].forEach((o) => closeSheet(o, true));
  stack.push(id);
  s.removeAttribute('inert');
  s.style.transform = '';
  s.classList.add('open');
  $('#scrim').classList.add('show');
  onSheetChange(id, true);
  const body = $('.sheet-body', s);
  if (body) body.scrollTop = 0;
}

export function closeSheet(id, silent) {
  const s = document.getElementById(id);
  const i = stack.indexOf(id);
  if (!s || i < 0) return;
  stack.splice(i, 1);
  s.style.transform = '';
  s.classList.remove('open');
  s.setAttribute('inert', '');
  if (!stack.length) $('#scrim').classList.remove('show');
  if (!silent) onSheetChange(id, false);
}

export function closeAllSheets() { [...stack].forEach((i) => closeSheet(i)); }
export function topSheet() { return stack[stack.length - 1]; }

export function initSheets(cb) {
  onSheetChange = cb || onSheetChange;
  $$('.sheet').forEach((s) => {
    s.setAttribute('inert', '');
    $$('[data-close]', s).forEach((b) => b.addEventListener('click', () => closeSheet(s.id)));
    const top = $('[data-drag]', s);
    if (top) attachDrag(s, top);
  });
  $('#scrim').addEventListener('click', closeAllSheets);
  $$('[data-open]').forEach((b) => b.addEventListener('click', () => openSheet(b.dataset.open)));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && stack.length) { closeSheet(topSheet()); e.preventDefault(); }
  });
}

function attachDrag(sheet, handle) {
  let id = null, y0 = 0, last = 0, lt = 0, v = 0, dy = 0;
  handle.addEventListener('pointerdown', (e) => {
    if (e.target.closest('button, a, input')) return;
    id = e.pointerId; y0 = e.clientY; last = y0; lt = e.timeStamp; v = 0; dy = 0;
    try { handle.setPointerCapture(id); } catch { /* ignora */ }
    sheet.classList.add('dragging');
  });
  handle.addEventListener('pointermove', (e) => {
    if (e.pointerId !== id) return;
    dy = Math.max(0, e.clientY - y0);
    const dt = e.timeStamp - lt;
    if (dt > 0) v = (e.clientY - last) / dt;
    last = e.clientY; lt = e.timeStamp;
    sheet.style.transform = `translate3d(0,${dy}px,0)`;
    const scrim = $('#scrim');
    scrim.style.opacity = String(clamp(1 - dy / (sheet.offsetHeight || 400), 0.1, 1));
  });
  const end = (e) => {
    if (e.pointerId !== id) return;
    id = null;
    sheet.classList.remove('dragging');
    $('#scrim').style.opacity = '';
    if (dy > 110 || v > 0.55) { haptic(6); closeSheet(sheet.id); } else sheet.style.transform = '';
  };
  handle.addEventListener('pointerup', end);
  handle.addEventListener('pointercancel', end);
}

/* ---------- Dialog di conferma ---------- */
export function confirmDialog({ title, message, ok, cancel, danger = false }) {
  return new Promise((resolve) => {
    const d = $('#dialog');
    $('#dlg-title').textContent = title;
    $('#dlg-text').textContent = message || '';
    const okb = $('#dlg-ok'), cb = $('#dlg-cancel');
    okb.textContent = ok || t('dlg.ok');
    cb.textContent = cancel || t('dlg.cancel');
    okb.classList.toggle('danger', danger);
    okb.classList.toggle('primary', !danger);
    d.hidden = false;
    requestAnimationFrame(() => requestAnimationFrame(() => d.classList.add('show')));
    cb.focus({ preventScroll: true });
    const finish = (v) => {
      d.classList.remove('show');
      setTimeout(() => { d.hidden = true; }, 220);
      okb.removeEventListener('click', yes);
      cb.removeEventListener('click', no);
      d.removeEventListener('click', bg);
      document.removeEventListener('keydown', key, true);
      resolve(v);
    };
    const yes = () => finish(true);
    const no = () => finish(false);
    const bg = (e) => { if (e.target === d) finish(false); };
    const key = (e) => { if (e.key === 'Escape') { e.stopPropagation(); finish(false); } };
    okb.addEventListener('click', yes);
    cb.addEventListener('click', no);
    d.addEventListener('click', bg);
    document.addEventListener('keydown', key, true);
  });
}

/* ---------- Controlli: segmented, switch, range ---------- */
export function setSeg(seg, value) {
  $$('button', seg).forEach((b) => {
    const on = b.dataset.v === String(value);
    b.classList.toggle('on', on);
    b.setAttribute('aria-checked', on ? 'true' : 'false');
  });
}
export function setSwitch(sw, on) {
  sw.setAttribute('aria-checked', on ? 'true' : 'false');
}

export function formatSize(n) {
  if (n == null) return '';
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return (i === 0 ? n : n.toFixed(n >= 100 ? 0 : 1)) + ' ' + u[i];
}
