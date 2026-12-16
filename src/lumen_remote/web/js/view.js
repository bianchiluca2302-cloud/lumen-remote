// Canvas dello schermo remoto: disegno frame, zoom, pan, cursore.
import { clamp } from './ui.js';

export class View {
  constructor({ stage, world, canvas, cursor, onChange, onFirstFrame }) {
    this.stage = stage; this.world = world; this.canvas = canvas; this.cursor = cursor;
    this.ctx = canvas.getContext('2d', { alpha: false });
    this.onChange = onChange || (() => {});
    this.onFirstFrame = onFirstFrame || (() => {});
    this.fw = 0; this.fh = 0;
    this.z = 1;            // zoom relativo al "adatta"
    this.cx = 0; this.cy = 0; // punto dell'immagine (px frame) al centro dello stage
    this.rect = { left: 0, top: 0, width: 1, height: 1 };
    this.busy = false; this.pending = null;
    this.hasFrame = false;
    this.curN = { x: 0.5, y: 0.5, vis: false };
    this.maxZoom = 8;
    this.cover = 0;        // altezza coperta in basso (tastiera + barra tasti)
    this.lift = 0;         // di quanto e' spostato verso l'alto lo schermo per non finire sotto la tastiera
    new ResizeObserver(() => { this.measure(); this.apply(); }).observe(stage);
    this.measure();
  }

  measure() {
    const r = this.stage.getBoundingClientRect();
    this.rect = { left: r.left, top: r.top, width: Math.max(1, r.width), height: Math.max(1, r.height) };
  }

  get fit() { return this.fw ? Math.min(this.rect.width / this.fw, this.rect.height / this.fh) : 1; }
  get scale() { return this.fit * this.z; }
  get zoomed() { return this.z > 1.02; }

  clampCenter() {
    const s = this.scale, { width: rw, height: rh } = this.rect;
    if (this.fw * s <= rw + 0.5) this.cx = this.fw / 2;
    else this.cx = clamp(this.cx, rw / 2 / s, this.fw - rw / 2 / s);
    if (this.fh * s <= rh + 0.5) this.cy = this.fh / 2;
    else this.cy = clamp(this.cy, rh / 2 / s, this.fh - rh / 2 / s);
  }

  apply() {
    if (!this.fw) return;
    this.clampCenter();
    const s = this.scale;
    const tx = this.rect.width / 2 - this.cx * s;
    const ty = this.rect.height / 2 - this.cy * s - this.lift;
    this.world.style.transform = `translate3d(${tx.toFixed(2)}px,${ty.toFixed(2)}px,0) scale(${s})`;
    this.world.style.setProperty('--inv', String(1 / s));
    this.onChange(this);
  }

  setFrameSize(w, h) {
    if (w === this.fw && h === this.fh) return;
    const first = !this.fw;
    this.fw = w; this.fh = h;
    this.canvas.width = w; this.canvas.height = h;
    this.world.style.width = w + 'px';
    this.world.style.height = h + 'px';
    this.z = 1; this.cx = w / 2; this.cy = h / 2;
    void first;
    this.apply();
    this.placeCursor();
  }

  /* ---- Frame ---- */
  pushFrame(f, ack) {
    if (this.busy) {
      if (this.pending) this.pending.ack(this.pending.f.seq); // scarta il vecchio ma conferma
      this.pending = { f, ack };
      return;
    }
    this.busy = true;
    this.decode(f, ack);
  }

  async decode(f, ack) {
    try {
      const bmp = await createImageBitmap(f.blob);
      this.setFrameSize(f.w || bmp.width, f.h || bmp.height);
      this.ctx.drawImage(bmp, 0, 0, this.fw, this.fh);
      if (bmp.close) bmp.close();
      if (!this.hasFrame) { this.hasFrame = true; this.onFirstFrame(); }
    } catch (e) {
      console.warn('frame', e);
    }
    ack(f.seq);
    this.busy = false;
    if (this.pending) {
      const p = this.pending; this.pending = null;
      this.busy = true;
      this.decode(p.f, p.ack);
    }
  }

  resetFrame() { this.hasFrame = false; }

  /* ---- Zoom / pan ---- */
  zoomAt(factor, clientX, clientY) {
    if (!this.fw) return;
    const old = this.scale;
    const nz = clamp(this.z * factor, 1, this.maxZoom);
    if (nz === this.z) return;
    const lx = clientX - this.rect.left - this.rect.width / 2;
    const ly = clientY - this.rect.top - this.rect.height / 2;
    const px = this.cx + lx / old, py = this.cy + ly / old; // punto immagine sotto il dito
    this.z = nz;
    const s = this.scale;
    this.cx = px - lx / s; this.cy = py - ly / s;
    this.apply();
  }

  panBy(dx, dy) {
    if (!this.fw) return;
    const s = this.scale;
    this.cx -= dx / s; this.cy -= dy / s;
    this.apply();
  }

  reset(animate = true) {
    if (!this.fw) return;
    if (animate) {
      this.world.classList.add('smooth');
      clearTimeout(this._st);
      this._st = setTimeout(() => this.world.classList.remove('smooth'), 420);
    }
    this.z = 1; this.cx = this.fw / 2; this.cy = this.fh / 2;
    this.apply();
  }

  toggleZoom(clientX, clientY) {
    if (this.zoomed) this.reset(); else {
      this.world.classList.add('smooth');
      setTimeout(() => this.world.classList.remove('smooth'), 420);
      this.zoomAt(2.5, clientX, clientY);
    }
  }

  /* ---- Coordinate ---- */
  toNorm(clientX, clientY) {
    const s = this.scale;
    const px = this.cx + (clientX - this.rect.left - this.rect.width / 2) / s;
    const py = this.cy + (clientY - this.rect.top - this.rect.height / 2) / s;
    return { x: clamp(px / this.fw, 0, 1), y: clamp(py / this.fh, 0, 1) };
  }

  /* ---- Tastiera: lo schermo sale quanto basta perche' il punto dove si scrive resti sopra barra tasti e tastiera ---- */
  setCover(px) {
    px = Math.max(0, Math.round(px));
    if (px === this.cover) return;
    this.cover = px;
    this.updateLift(true);
  }
  updateLift(smooth = false) {
    if (!this.fw) return;
    let lift = 0;
    if (this.cover > 0) {
      const s = this.scale;
      const ty0 = this.rect.height / 2 - this.cy * s;                       // senza sollevamento
      const curY = ty0 + this.curN.y * this.fh * s;                          // y del cursore nello stage
      const free = this.rect.height - this.cover - 28;                       // limite basso visibile
      lift = Math.max(0, curY - free);
      lift = Math.min(lift, this.cover, Math.max(0, curY - 64));             // non oltre la tastiera, e il cursore non esce dall'alto
    }
    lift = Math.round(lift);
    if (lift === this.lift) return;
    this.lift = lift;
    if (smooth) {
      this.world.classList.add('smooth');
      clearTimeout(this._st);
      this._st = setTimeout(() => this.world.classList.remove('smooth'), 420);
    }
    this.apply();
  }

  /* ---- Cursore remoto ---- */
  setCursor(x, y, vis) {
    this.curN = { x, y, vis: vis !== false };
    this.placeCursor();
    if (this.cover > 0) this.updateLift(true);
  }
  placeCursor() {
    if (!this.fw) return;
    const c = this.curN;
    this.cursor.style.opacity = c.vis ? '1' : '0';
    this.cursor.style.transform = `translate3d(${c.x * this.fw}px,${c.y * this.fh}px,0) scale(var(--inv,1))`;
  }

  /* Tiene il cursore dentro lo schermo quando si e' zoomati (modalita' touchpad) */
  followCursor() {
    if (!this.zoomed || !this.fw) return;
    const s = this.scale, m = 56 / s;
    const px = this.curN.x * this.fw, py = this.curN.y * this.fh;
    const hw = this.rect.width / 2 / s, hh = this.rect.height / 2 / s;
    let moved = false;
    if (px < this.cx - hw + m) { this.cx = px + hw - m; moved = true; }
    else if (px > this.cx + hw - m) { this.cx = px - hw + m; moved = true; }
    if (py < this.cy - hh + m) { this.cy = py + hh - m; moved = true; }
    else if (py > this.cy + hh - m) { this.cy = py - hh + m; moved = true; }
    if (moved) this.apply();
  }
}
