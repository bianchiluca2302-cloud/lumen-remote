"""Bozze delle icone di Lumen Remote (app, interfaccia PC e icona di stato nella barra di Windows)."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "docs" / "icone"
S = 4  # supersampling
STATE = {"verde": (46, 204, 113), "giallo": (250, 190, 40), "rosso": (235, 64, 64)}
V1, V2 = (143, 150, 255), (181, 123, 255)


def grad(size):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size)
            px[x, y] = tuple(int(V1[i] + (V2[i] - V1[i]) * t) for i in range(3))
    return img


def tile(size, bg=None):
    """Quadrato arrotondato con sfumatura viola."""
    big = size * S
    base = grad(big).convert("RGBA")
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, big - 1, big - 1], radius=int(big * .29), fill=255)
    base.putalpha(m)
    return base


def dot(d, cx, cy, r, col):
    d.ellipse([cx - r - r * .28, cy - r - r * .28, cx + r + r * .28, cy + r + r * .28], fill=(12, 13, 24, 255))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (255,))


def concept_a(size, col):
    """Monitor con cursore (il logo attuale)."""
    im = tile(size); d = ImageDraw.Draw(im); b = size * S; w = max(2, int(b * .05))
    d.rounded_rectangle([b * .23, b * .27, b * .77, b * .62], radius=b * .07, outline="white", width=w)
    d.line([b * .40, b * .74, b * .60, b * .74], fill="white", width=w)
    d.polygon([(b * .46, b * .44), (b * .60, b * .51), (b * .54, b * .53), (b * .51, b * .59)], fill="white")
    dot(d, b * .76, b * .76, b * .13, col)
    return im.resize((size, size), Image.LANCZOS)


def concept_b(size, col):
    """Luce: anello luminoso con punto centrale (richiama 'lumen')."""
    im = tile(size); d = ImageDraw.Draw(im); b = size * S; c = b / 2; w = int(b * .07)
    d.ellipse([c - b * .27, c - b * .27, c + b * .27, c + b * .27], outline="white", width=w)
    for k in range(8):
        a = k * math.pi / 4
        d.line([c + math.cos(a) * b * .33, c + math.sin(a) * b * .33, c + math.cos(a) * b * .40, c + math.sin(a) * b * .40],
               fill=(255, 255, 255, 200), width=int(b * .035))
    d.ellipse([c - b * .09, c - b * .09, c + b * .09, c + b * .09], fill="white")
    dot(d, b * .76, b * .76, b * .13, col)
    return im.resize((size, size), Image.LANCZOS)


def concept_c(size, col):
    """Schermo con onde di collegamento."""
    im = tile(size); d = ImageDraw.Draw(im); b = size * S; w = int(b * .05)
    d.rounded_rectangle([b * .22, b * .30, b * .62, b * .60], radius=b * .06, outline="white", width=w)
    d.line([b * .35, b * .70, b * .49, b * .70], fill="white", width=w)
    for i, r in enumerate((.11, .19, .27)):
        d.arc([b * .62 - b * r, b * .45 - b * r, b * .62 + b * r, b * .45 + b * r], -50, 50, fill="white", width=int(b * .04))
    dot(d, b * .76, b * .76, b * .13, col)
    return im.resize((size, size), Image.LANCZOS)


def concept_d(size, col):
    """Cursore grande, minimale: leggibile anche a 16 px."""
    im = tile(size); d = ImageDraw.Draw(im); b = size * S
    d.polygon([(b * .30, b * .20), (b * .70, b * .56), (b * .52, b * .58), (b * .42, b * .78)], fill="white")
    dot(d, b * .76, b * .76, b * .15, col)
    return im.resize((size, size), Image.LANCZOS)


CONCEPTS = [("A  Schermo e cursore", concept_a), ("B  Luce (lumen)", concept_b),
            ("C  Schermo collegato", concept_c), ("D  Solo cursore", concept_d)]


def font(sz):
    for p in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def main():
    W, rowh = 1400, 250
    sheet = Image.new("RGB", (W, 150 + rowh * len(CONCEPTS)), (14, 15, 26))
    d = ImageDraw.Draw(sheet)
    d.text((40, 30), "Icona di stato: verde = qualcuno collegato   giallo = pronto, nessuno collegato   rosso = non raggiungibile",
           font=font(26), fill="white")
    d.text((40, 76), "Grandi: app e interfaccia PC.  Piccole (32 e 16 px): come appaiono nella barra di Windows.", font=font(22), fill=(170, 175, 200))
    for r, (name, fn) in enumerate(CONCEPTS):
        y = 150 + r * rowh
        d.text((40, y + 90), name, font=font(30), fill="white")
        for i, (st, col) in enumerate(STATE.items()):
            x = 420 + i * 320
            sheet.paste(fn(180, col), (x, y + 20), fn(180, col))
            small = fn(32, col); sheet.paste(small, (x + 195, y + 40), small)
            tiny = fn(16, col); sheet.paste(tiny, (x + 200, y + 100), tiny)
            d.text((x + 195, y + 150), st, font=font(20), fill=(170, 175, 200))
    sheet.save(OUT / "bozze-icone.png")
    for letter, (name, fn) in zip("abcd", CONCEPTS):
        for st, col in STATE.items():
            fn(256, col).save(OUT / f"{letter}-{st}.png")


main()
