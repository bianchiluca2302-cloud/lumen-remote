// HTTP + WebSocket con riconnessione automatica.
export async function api(path, { method = 'GET', body } = {}) {
  try {
    const r = await fetch(path, {
      method,
      credentials: 'same-origin',
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    let data = null;
    try { data = await r.json(); } catch { /* corpo non JSON */ }
    return { status: r.status, ok: r.ok, data };
  } catch {
    return { status: 0, ok: false, data: null };
  }
}

export class Link {
  constructor() {
    this.h = {};
    this.ws = null;
    this.state = 'closed';
    this.attempt = 0;
    this.manual = false;
    this.ended = false;
    this.rtt = null;
    this.frames = 0;
    this.fps = 0;
    this.timers = [];
  }

  on(ev, fn) { (this.h[ev] ||= []).push(fn); return this; }
  emit(ev, ...a) { (this.h[ev] || []).forEach((f) => { try { f(...a); } catch (e) { console.error(ev, e); } }); }

  setState(s) {
    if (this.state === s) return;
    this.state = s;
    this.emit('state', s, this.attempt);
  }

  connect() {
    this.manual = false;
    this.ended = false;
    this.open();
    if (!this._bound) {
      this._bound = true;
      window.addEventListener('online', () => this.kick());
      document.addEventListener('visibilitychange', () => { if (!document.hidden) this.kick(); });
    }
  }

  kick() {
    if (this.state === 'reconnecting') { clearTimeout(this.rt); this.open(); }
  }

  open() {
    clearTimeout(this.rt);
    this.setState(this.attempt ? 'reconnecting' : 'connecting');
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    let ws;
    try { ws = new WebSocket(`${proto}//${location.host}/ws`); } catch { this.scheduleReconnect(); return; }
    ws.binaryType = 'arraybuffer';
    this.ws = ws;
    ws.onopen = () => {
      if (this.ws !== ws) return;
      this.attempt = 0;
      this.setState('open');
      this.startTimers();
    };
    ws.onmessage = (ev) => this.onMessage(ev);
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.stopTimers();
      this.ws = null;
      if (this.manual) { this.setState('closed'); return; }
      if (this.ended) { this.setState('ended'); return; }
      this.scheduleReconnect();
    };
    ws.onerror = () => { /* onclose segue */ };
  }

  async scheduleReconnect() {
    this.attempt++;
    this.setState('reconnecting');
    this.emit('state', 'reconnecting', this.attempt);
    // la sessione e' ancora valida?
    const r = await api('/api/session');
    if (r.status === 401) { this.manual = true; this.setState('closed'); this.emit('authlost'); return; }
    const d = Math.min(8000, 500 * Math.pow(1.7, this.attempt - 1)) * (0.8 + Math.random() * 0.4);
    clearTimeout(this.rt);
    this.rt = setTimeout(() => this.open(), d);
  }

  startTimers() {
    this.stopTimers();
    const ping = () => this.send({ t: 'ping', ts: Math.round(performance.now()) });
    ping();
    this.timers.push(setInterval(ping, 2000));
    this.timers.push(setInterval(() => {
      this.fps = this.frames; this.frames = 0;
      this.emit('stats', { rtt: this.rtt, fps: this.fps });
    }, 1000));
  }
  stopTimers() { this.timers.forEach(clearInterval); this.timers = []; }

  onMessage(ev) {
    if (typeof ev.data === 'string') {
      let m;
      try { m = JSON.parse(ev.data); } catch { return; }
      if (m.t === 'pong') {
        this.rtt = Math.max(0, Math.round(performance.now() - m.ts));
        this.emit('stats', { rtt: this.rtt, fps: this.fps });
        return;
      }
      if (m.t === 'bye') { this.ended = true; }
      this.emit(m.t, m);
      return;
    }
    const buf = ev.data;
    if (!(buf instanceof ArrayBuffer) || buf.byteLength < 2) return;
    const dv = new DataView(buf);
    const type = dv.getUint8(0);
    if (type === 1 && buf.byteLength > 10) {
      this.frames++;
      const f = {
        monitor: dv.getUint8(1), w: dv.getUint16(2), h: dv.getUint16(4), seq: dv.getUint32(6),
        blob: new Blob([buf.slice(10)], { type: 'image/jpeg' }),
      };
      this.emit('frame', f);
    } else if (type === 2 && buf.byteLength > 6) {
      this.emit('audio', { channels: dv.getUint8(1), rate: dv.getUint32(2), data: buf.slice(6) });
    }
  }

  send(obj) {
    if (this.ws && this.ws.readyState === 1) { this.ws.send(JSON.stringify(obj)); return true; }
    return false;
  }

  close() {
    this.manual = true;
    clearTimeout(this.rt);
    this.stopTimers();
    if (this.ws) { try { this.ws.close(); } catch { /* ignora */ } }
    this.ws = null;
    this.setState('closed');
  }
}
