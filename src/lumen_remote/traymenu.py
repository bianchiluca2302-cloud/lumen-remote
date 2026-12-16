"""Menu del tasto destro sull'icona, nello stesso stile del pannello: vetro sfocato, angoli stondati,
riflesso in alto e evidenziazione viola. Il menu nativo di Windows non si puo' stilizzare, quindi qui e'
disegnato da noi (Pillow) dentro una finestrella senza bordi (tkinter, in un thread suo).

Lo sfondo e' una "foto" sfocata di cio' che c'e' sotto il menu (schermo al momento dell'apertura), scurita e
con un riflesso diagonale: l'effetto vetro del pannello, senza servire trasparenza vera.
"""

from __future__ import annotations

import ctypes
import queue
import threading
import time

KEY = (1, 2, 3)           # colore "trasparente" agli angoli
KEYHEX = "#010203"
W = 316                   # larghezza in pixel
SS = 2                    # supersampling
PAD, ROW, SEP, HEAD, LABEL, R = 8, 36, 11, 46, 26, 18
ACCENT = (129, 140, 248)


def _font(names, size):
    from PIL import ImageFont
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default()


class GlassMenu:
    """items: lista di dict {"k": "status"|"item"|"label"|"sep"|"dev", "text", "icon", "fn", "danger", "sub"}"""

    def __init__(self, build_items) -> None:
        self.build_items = build_items
        self.q: queue.Queue = queue.Queue()
        self.ready = threading.Event()
        threading.Thread(target=self._run, daemon=True, name="lumen-menu").start()

    def show(self, x: int, y: int) -> None:
        self.q.put((x, y))

    # ------------------------------------------------------------------ thread Tk

    def _run(self) -> None:
        import tkinter as tk
        self.tk = tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.win = None
        self.items: list[dict] = []
        self.rects: list[tuple[int, int, dict]] = []
        self.base = None
        self.hover = -1
        self.shown_at = 0.0
        self.f_text = (2, None)
        self.root.after(60, self._pump)
        self.root.mainloop()

    def _pump(self) -> None:
        try:
            while True:
                x, y = self.q.get_nowait()
                if self.win is not None and self.win.winfo_viewable():
                    self.hide()
                else:
                    self._open(x, y)
        except queue.Empty:
            pass
        if self.win is not None and self.win.winfo_viewable():
            self._watch_focus()
        self.root.after(60, self._pump)

    def _watch_focus(self) -> None:
        if time.monotonic() - self.shown_at < .4:
            return
        try:
            u = ctypes.windll.user32
            mine = u.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            fg = u.GetForegroundWindow()
            if fg not in (mine, self.win.winfo_id()):
                self.hide()
        except Exception:
            pass

    def hide(self) -> None:
        if self.win is not None:
            self.win.withdraw()

    # ------------------------------------------------------------------ disegno

    def _layout(self, items):
        y, rects = PAD, []
        for it in items:
            h = {"status": HEAD, "sep": SEP, "label": LABEL}.get(it["k"], ROW)
            rects.append((y, y + h, it))
            y += h
        return rects, y + PAD

    def _open(self, x: int, y: int) -> None:
        from PIL import ImageGrab, ImageTk
        self.items = self.build_items()
        self.rects, height = self._layout(self.items)
        u = ctypes.windll.user32
        sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        left = min(max(8, x - W), sw - W - 8)
        top = max(8, min(y - height - 10, sh - height - 8))
        try:
            shot = ImageGrab.grab((left, top, left + W, top + height)).convert("RGB")
        except Exception:
            from PIL import Image
            shot = Image.new("RGB", (W, height), (14, 15, 26))
        self.base = self._background(shot, height)
        self.hover = -1
        self._paint()
        tk = self.tk
        if self.win is None:
            self.win = tk.Toplevel(self.root)
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
            self.win.configure(bg=KEYHEX)
            self.win.attributes("-transparentcolor", KEYHEX)
            self.lbl = tk.Label(self.win, bd=0, highlightthickness=0, bg=KEYHEX, cursor="hand2")
            self.lbl.pack()
            self.lbl.bind("<Motion>", self._motion)
            self.lbl.bind("<Leave>", lambda e: self._set_hover(-1))
            self.lbl.bind("<Button-1>", self._click)
            self.win.bind("<Escape>", lambda e: self.hide())
        self.lbl.configure(image=self.photo)
        self.win.geometry(f"{W}x{height}+{left}+{top}")
        self.win.deiconify()
        self.win.lift()
        self.shown_at = time.monotonic()
        try:
            u.SetForegroundWindow(u.GetParent(self.win.winfo_id()) or self.win.winfo_id())
        except Exception:
            pass
        _ = ImageTk

    def _background(self, shot, height):
        """Vetro: sfondo sfocato e scurito + riflesso diagonale + bordo chiaro, con gli angoli stondati."""
        from PIL import Image, ImageChops, ImageDraw, ImageFilter
        s = SS
        w2, h2 = W * s, height * s
        bg = shot.resize((w2, h2), Image.LANCZOS).filter(ImageFilter.GaussianBlur(14 * s))
        tint = Image.new("RGB", (w2, h2), (13, 14, 26))
        bg = Image.blend(bg, tint, .78).convert("RGBA")
        # colore viola molto leggero in alto a sinistra, come lo sfondo del pannello
        glow = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([-w2 * .5, -h2 * .45, w2 * .75, h2 * .4], fill=(99, 102, 241, 62))
        bg.alpha_composite(glow.filter(ImageFilter.GaussianBlur(40 * s)))
        # riflesso diagonale
        tiny = Image.new("L", (2, 2))
        tiny.putdata([255, 120, 120, 0])
        ramp = tiny.resize((w2, h2), Image.BILINEAR).point(lambda v: int(v * .085))
        shine = Image.new("RGBA", (w2, h2), (255, 255, 255, 0))
        shine.putalpha(ramp)
        bg.alpha_composite(shine)
        d = ImageDraw.Draw(bg)
        d.line([(R * s, 1), (w2 - R * s, 1)], fill=(255, 255, 255, 46), width=s)       # luce sul bordo alto
        mask = Image.new("L", (w2, h2), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w2 - 1, h2 - 1], radius=R * s, fill=255)
        edge = Image.new("L", (w2, h2), 0)
        ImageDraw.Draw(edge).rounded_rectangle([0, 0, w2 - 1, h2 - 1], radius=R * s, outline=255, width=s)
        border = Image.new("RGBA", (w2, h2), (255, 255, 255, 0))
        border.putalpha(ImageChops.multiply(edge, Image.new("L", (w2, h2), 40)))
        bg.alpha_composite(border)
        out = Image.new("RGBA", (w2, h2), KEY + (255,))
        out.paste(bg, (0, 0), mask)
        return out

    def _paint(self) -> None:
        from PIL import Image, ImageDraw, ImageTk
        s = SS
        img = self.base.copy()
        d = ImageDraw.Draw(img, "RGBA")
        f = _font(["segoeui.ttf"], 13 * s)
        fb = _font(["segoeuib.ttf"], 13 * s)
        fs = _font(["segoeui.ttf"], 11 * s)
        fl = _font(["segoeuib.ttf"], 10 * s)
        fi = _font(["SegoeIcons.ttf", "segmdl2.ttf"], 15 * s)
        for i, (y0, y1, it) in enumerate(self.rects):
            k = it["k"]
            if k == "sep":
                yy = (y0 + y1) // 2 * s
                d.line([(16 * s, yy), ((W - 16) * s, yy)], fill=(255, 255, 255, 26), width=s)
                continue
            if k == "label":
                d.text((18 * s, (y0 + 8) * s), it["text"], font=fl, fill=(120, 126, 156, 255))
                continue
            if k == "status":
                c = {"green": (52, 211, 153), "yellow": (251, 191, 36), "red": (251, 113, 133)}.get(it.get("color"), (140, 146, 173))
                cy = (y0 + y1) // 2 * s
                d.ellipse([20 * s, cy - 5 * s, 30 * s, cy + 5 * s], fill=c + (255,))
                glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
                ImageDraw.Draw(glow).ellipse([16 * s, cy - 9 * s, 34 * s, cy + 9 * s], fill=c + (70,))
                img.alpha_composite(glow)
                d = ImageDraw.Draw(img, "RGBA")
                d.text((42 * s, cy - 15 * s), "Lumen Remote", font=fb, fill=(236, 238, 248, 255))
                d.text((42 * s, cy + 2 * s), it["text"], font=fs, fill=(141, 146, 173, 255))
                continue
            on = (i == self.hover) and not it.get("disabled")
            if on:
                d.rounded_rectangle([6 * s, (y0 + 2) * s, (W - 6) * s, (y1 - 2) * s], radius=11 * s,
                                    fill=(99, 102, 241, 78), outline=ACCENT + (110,), width=s)
            cy = (y0 + y1) // 2 * s
            col = (251, 113, 133, 255) if it.get("danger") else (236, 238, 248, 255)
            icol = (251, 113, 133, 255) if it.get("danger") else (165, 168, 255, 255)
            if it.get("disabled"):
                col = icol = (110, 116, 146, 255)
            if it.get("icon"):
                d.text((22 * s, cy - 10 * s), it["icon"], font=fi, fill=icol)
            d.text((50 * s, cy - 10 * s), it["text"], font=f, fill=col)
            if it.get("sub"):
                tw = d.textlength(it["sub"], font=fs)
                d.text(((W - 16) * s - tw, cy - 8 * s), it["sub"], font=fs, fill=(141, 146, 173, 255))
        out = img.resize((W, img.size[1] // s), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(out)
        if getattr(self, "lbl", None):
            self.lbl.configure(image=self.photo)

    # ------------------------------------------------------------------ mouse

    def _index_at(self, y: int) -> int:
        for i, (y0, y1, it) in enumerate(self.rects):
            if y0 <= y < y1 and it["k"] in ("item", "dev"):
                return i
        return -1

    def _motion(self, e) -> None:
        self._set_hover(self._index_at(e.y))

    def _set_hover(self, i: int) -> None:
        if i != self.hover:
            self.hover = i
            self._paint()

    def _click(self, e) -> None:
        i = self._index_at(e.y)
        if i < 0:
            return
        it = self.rects[i][2]
        if it.get("disabled") or not it.get("fn"):
            return
        self.hide()
        threading.Thread(target=it["fn"], daemon=True).start()
