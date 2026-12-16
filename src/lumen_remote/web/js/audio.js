// Riproduzione dell'audio PCM int16 ricevuto dal WebSocket.
export class AudioOut {
  constructor() { this.ctx = null; this.next = 0; this.on = false; }

  async enable() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return false;
    if (!this.ctx) this.ctx = new AC({ latencyHint: 'interactive' });
    try { await this.ctx.resume(); } catch { /* ignora */ }
    this.on = true;
    this.next = 0;
    return true;
  }

  disable() { this.on = false; }

  push({ channels, rate, data }) {
    if (!this.on || !this.ctx) return;
    const pcm = new Int16Array(data, 0, Math.floor(data.byteLength / 2));
    const frames = Math.floor(pcm.length / channels);
    if (!frames) return;
    const buf = this.ctx.createBuffer(channels, frames, rate);
    for (let c = 0; c < channels; c++) {
      const ch = buf.getChannelData(c);
      for (let i = 0; i < frames; i++) ch[i] = pcm[i * channels + c] / 32768;
    }
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.connect(this.ctx.destination);
    const now = this.ctx.currentTime;
    if (this.next < now + 0.02) this.next = now + 0.06; // piccolo buffer iniziale
    if (this.next - now > 0.6) return; // troppo in ritardo: scarta
    src.start(this.next);
    this.next += buf.duration;
  }
}
