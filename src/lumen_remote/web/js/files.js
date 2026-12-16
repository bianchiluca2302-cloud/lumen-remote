// File manager: navigazione, download, upload con progresso.
import { api } from './net.js';
import { t } from './i18n.js';
import { $, el, toast, confirmDialog, formatSize, haptic } from './ui.js';
import { icon } from './icons.js';

const EXT = {
  image: 'jpg jpeg png gif webp bmp svg heic ico tif tiff',
  video: 'mp4 mkv mov avi webm wmv m4v',
  music: 'mp3 wav flac aac ogg m4a wma',
  archive: 'zip rar 7z tar gz bz2 xz iso',
  code: 'js ts py json html css xml c cpp h cs java rs go sh bat ps1 yml yaml md ini cfg',
  doc: 'txt pdf doc docx xls xlsx ppt pptx odt rtf csv log',
};
function kindOf(name) {
  const e = (name.split('.').pop() || '').toLowerCase();
  for (const k in EXT) if (EXT[k].split(' ').includes(e)) return k;
  return 'file';
}

export class Files {
  constructor({ getRoot }) {
    this.getRoot = getRoot;
    this.path = '';
    this.parent = null;
    this.queue = [];
    this.running = false;
    this.loaded = false;
    this.list = $('#f-list');
    this.input = $('#f-input');
    $('#f-upload').addEventListener('click', () => this.input.click());
    $('#f-up').addEventListener('click', () => { if (this.parent != null) this.load(this.parent); });
    this.input.addEventListener('change', () => {
      const files = [...this.input.files];
      this.input.value = '';
      files.forEach((f) => this.enqueue(f));
    });
  }

  sep() { return this.path.includes('\\') || /^[A-Za-z]:/.test(this.path) ? '\\' : '/'; }

  join(dir, name) {
    const s = dir.includes('\\') || /^[A-Za-z]:/.test(dir) ? '\\' : '/';
    return dir.endsWith(s) ? dir + name : dir + s + name;
  }

  async open() {
    if (!this.loaded) await this.load(this.path || '');
  }

  async load(path) {
    $('#f-loading').hidden = false;
    $('#f-empty').hidden = true;
    this.list.innerHTML = '';
    const r = await api('/api/files?path=' + encodeURIComponent(path || ''));
    $('#f-loading').hidden = true;
    if (!r.ok) {
      const code = r.data && r.data.error;
      toast(code === 'outside_root' ? t('files.outside') : code === 'not_found' ? t('files.notfound') : t('files.error'), { kind: 'err' });
      if (!this.loaded && path) return this.load('');
      if (!this.loaded) $('#f-empty').hidden = false;
      return;
    }
    this.loaded = true;
    const d = r.data;
    this.path = d.path;
    this.parent = d.parent || null;
    this.render(d);
  }

  render(d) {
    $('#f-up').disabled = !d.parent;
    this.renderCrumbs(d.path);
    // unita'
    const dr = $('#drives');
    dr.innerHTML = '';
    if (d.drives && d.drives.length > 1) {
      dr.hidden = false;
      d.drives.forEach((x) => {
        const b = el('button', 'chip' + (d.path.toUpperCase().startsWith(x.toUpperCase().slice(0, 2)) ? ' on' : ''));
        b.type = 'button';
        b.innerHTML = icon('drive');
        b.append(x.replace(/\\$/, ''));
        b.setAttribute('aria-label', t('files.drive') + ' ' + x);
        b.addEventListener('click', () => { haptic(6); this.load(x); });
        dr.appendChild(b);
      });
    } else dr.hidden = true;

    const entries = [...(d.entries || [])].sort((a, b) =>
      (b.dir - a.dir) || a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' }));
    this.list.innerHTML = '';
    $('#f-empty').hidden = entries.length > 0;
    entries.forEach((e, i) => {
      const li = el('li', 'frow');
      li.style.setProperty('--i', Math.min(i, 14));
      const full = this.join(d.path, e.name);
      const main = el('button', 'frow-main');
      main.type = 'button';
      const kind = e.dir ? 'folder' : kindOf(e.name);
      const ic = el('span', 'ficon k-' + kind);
      ic.innerHTML = icon(kind);
      const txt = el('span', 'ftext');
      txt.appendChild(el('span', 'fname', e.name));
      const meta = e.dir ? t('files.folder') : [formatSize(e.size), this.fmtDate(e.mtime)].filter(Boolean).join(' · ');
      txt.appendChild(el('span', 'fmeta', meta));
      main.append(ic, txt);
      li.appendChild(main);
      if (e.dir) {
        main.addEventListener('click', () => { haptic(6); this.load(full); });
        const ch = el('span', 'fchev'); ch.innerHTML = icon('right'); li.appendChild(ch);
      } else {
        const a = el('a', 'icon-btn fdl');
        a.href = '/api/download?path=' + encodeURIComponent(full);
        a.setAttribute('download', e.name);
        a.setAttribute('aria-label', t('files.download') + ' ' + e.name);
        a.innerHTML = icon('download');
        main.addEventListener('click', () => a.click());
        li.appendChild(a);
      }
      this.list.appendChild(li);
    });
  }

  fmtDate(ts) {
    if (!ts) return '';
    try { return new Date(ts * 1000).toLocaleDateString(document.documentElement.lang, { day: '2-digit', month: 'short', year: 'numeric' }); } catch { return ''; }
  }

  renderCrumbs(path) {
    const nav = $('#crumbs');
    nav.innerHTML = '';
    const win = path.includes('\\') || /^[A-Za-z]:/.test(path);
    const parts = path.split(win ? '\\' : '/').filter(Boolean);
    const segs = [];
    let acc = win ? '' : '/';
    if (!win) segs.push({ label: '/', path: '/' });
    parts.forEach((p, i) => {
      acc = win ? (i === 0 ? p + '\\' : acc + (acc.endsWith('\\') ? '' : '\\') + p) : acc + (acc.endsWith('/') ? '' : '/') + p;
      segs.push({ label: win && i === 0 ? p : p, path: acc });
    });
    segs.forEach((s, i) => {
      if (i) { const sp = el('span', 'csep'); sp.innerHTML = icon('right'); nav.appendChild(sp); }
      const b = el('button', 'crumb' + (i === segs.length - 1 ? ' cur' : ''), s.label);
      b.type = 'button';
      b.addEventListener('click', () => { if (i !== segs.length - 1) this.load(s.path); });
      nav.appendChild(b);
    });
    requestAnimationFrame(() => { nav.scrollLeft = nav.scrollWidth; });
  }

  /* ---------- upload ---------- */
  enqueue(file) {
    const row = el('div', 'up');
    row.innerHTML = icon('upload');
    const t1 = el('div', 'up-t');
    const name = el('span', 'up-name', file.name);
    const st = el('span', 'up-st', '0%');
    t1.append(name, st);
    const bar = el('div', 'up-bar'); const fill = el('i'); bar.appendChild(fill);
    const wrap = el('div', 'up-w'); wrap.append(t1, bar);
    row.appendChild(wrap);
    $('#uploads').prepend(row);
    this.queue.push({ file, row, st, fill, dir: this.path });
    this.pump();
  }

  async pump() {
    if (this.running) return;
    this.running = true;
    while (this.queue.length) {
      const it = this.queue.shift();
      await this.uploadItem(it);
    }
    this.running = false;
  }

  async uploadItem(it) {
    let overwrite = false;
    for (;;) {
      const r = await this.xhr(it, overwrite);
      if (r.status === 409 && !overwrite) {
        const ok = await confirmDialog({
          title: t('files.exists.title'), message: t('files.exists.text', { name: it.file.name }),
          ok: t('files.overwrite'), danger: true,
        });
        if (!ok) { this.finish(it, 'skip'); return; }
        overwrite = true;
        continue;
      }
      if (r.status >= 200 && r.status < 300) {
        this.finish(it, 'ok');
        toast(t('files.updone', { name: it.file.name }), { kind: 'ok' });
        if (it.dir === this.path) this.load(this.path);
      } else if (r.status === 413) {
        this.finish(it, 'err', t('files.toolarge', { name: it.file.name }));
      } else {
        this.finish(it, 'err', t('files.upfail', { name: it.file.name }));
      }
      return;
    }
  }

  finish(it, kind, msg) {
    it.row.classList.add(kind);
    it.st.textContent = kind === 'ok' ? '100%' : kind === 'skip' ? t('files.skipped') : '!';
    if (kind === 'ok') it.fill.style.transform = 'scaleX(1)';
    if (msg) toast(msg, { kind: 'err', duration: 4200 });
    setTimeout(() => { it.row.classList.add('gone'); setTimeout(() => it.row.remove(), 400); }, kind === 'err' ? 5000 : 1800);
  }

  xhr(it, overwrite) {
    return new Promise((resolve) => {
      const x = new XMLHttpRequest();
      const q = `dir=${encodeURIComponent(it.dir)}&name=${encodeURIComponent(it.file.name)}${overwrite ? '&overwrite=1' : ''}`;
      x.open('POST', '/api/upload?' + q);
      x.setRequestHeader('Content-Type', 'application/octet-stream');
      x.upload.onprogress = (e) => {
        if (!e.lengthComputable) return;
        const f = e.loaded / e.total;
        it.fill.style.transform = `scaleX(${f})`;
        it.st.textContent = Math.round(f * 100) + '%';
      };
      x.onload = () => resolve({ status: x.status });
      x.onerror = () => resolve({ status: 0 });
      x.send(it.file);
    });
  }
}
