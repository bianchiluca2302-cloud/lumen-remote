"""Server finto per provare il frontend di Lumen Remote (segue PROTOCOL.md).

Avvio:  python tools/mock_server.py [--port 8765] [--sas]
Password: demo
"""
import argparse
import asyncio
import io
import json
import math
import secrets
import struct
import time
from pathlib import Path

from aiohttp import web, WSMsgType
from PIL import Image, ImageDraw, ImageFont

WEB = Path(__file__).resolve().parent.parent / "src" / "lumen_remote" / "web"
PASSWORD = "demo"
SESSIONS: set[str] = set()
FAILS = {"n": 0, "until": 0.0}
ARGS = None

MONITORS = [
    {"id": 1, "width": 1920, "height": 1080, "left": 0, "top": 0, "primary": True},
    {"id": 2, "width": 1280, "height": 1024, "left": 1920, "top": 0, "primary": False},
]

# Albero di cartelle finto (percorsi Windows)
NOW = int(time.time())
TREE = {
    "C:\\": ["Users", "Windows", "Program Files", ("pagefile.sys", 4_000_000_000)],
    "C:\\Users": ["Luca"],
    "C:\\Users\\Luca": ["Documenti", "Immagini", "Download", "Musica", ("note.txt", 1240), ("progetto.zip", 48_200_000)],
    "C:\\Users\\Luca\\Documenti": ["Fatture 2026", ("Relazione.docx", 88_400), ("Budget.xlsx", 31_900), ("manuale.pdf", 2_900_000)],
    "C:\\Users\\Luca\\Documenti\\Fatture 2026": [("fattura-001.pdf", 120_300), ("fattura-002.pdf", 118_900)],
    "C:\\Users\\Luca\\Immagini": [("vacanza.jpg", 3_400_000), ("screenshot.png", 812_000), ("logo.svg", 4_100), ("clip.mp4", 52_000_000)],
    "C:\\Users\\Luca\\Download": [],
    "C:\\Users\\Luca\\Musica": [("brano.mp3", 5_600_000), ("script.py", 2_200)],
    "D:\\": ["Backup", ("archivio.7z", 900_000_000)],
    "D:\\Backup": [("db.bak", 120_000_000)],
}
UPLOADED: dict[str, set[str]] = {}


def font(size):
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


FONT_CACHE: dict[int, ImageFont.ImageFont] = {}


def f(size):
    size = max(8, int(size))
    if size not in FONT_CACHE:
        FONT_CACHE[size] = font(size)
    return FONT_CACHE[size]


BG_CACHE: dict[tuple, Image.Image] = {}


def background(w, h, mon):
    key = (w, h, mon)
    if key not in BG_CACHE:
        img = Image.new("RGB", (w, h))
        px = ImageDraw.Draw(img)
        a, b = ((26, 36, 92), (120, 60, 160)) if mon == 1 else ((18, 70, 80), (30, 120, 100))
        for y in range(h):
            t = y / h
            px.line([(0, y), (w, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
        BG_CACHE[key] = img
    return BG_CACHE[key].copy()


def render(w, h, mon, n, cur):
    s = w / 1920
    img = background(w, h, mon)
    d = ImageDraw.Draw(img)
    # barra attivita'
    th = int(48 * s)
    d.rectangle([0, h - th, w, h], fill=(18, 20, 34))
    for i in range(5):
        x = int((20 + i * 52) * s)
        d.rounded_rectangle([x, h - th + int(8 * s), x + int(34 * s), h - int(8 * s)], radius=int(8 * s),
                            fill=[(127, 134, 255), (70, 217, 160), (255, 191, 94), (255, 107, 129), (90, 160, 255)][i])
    clock = time.strftime("%H:%M:%S")
    d.text((w - int(150 * s), h - th + int(10 * s)), clock, fill=(235, 238, 255), font=f(24 * s))
    # finestre
    def window(x, y, ww, hh, title, lines):
        x, y, ww, hh = int(x * s), int(y * s), int(ww * s), int(hh * s)
        d.rounded_rectangle([x + 6, y + 8, x + ww + 6, y + hh + 8], radius=int(14 * s), fill=(8, 8, 18))
        d.rounded_rectangle([x, y, x + ww, y + hh], radius=int(14 * s), fill=(244, 245, 252))
        d.rounded_rectangle([x, y, x + ww, y + int(42 * s)], radius=int(14 * s), fill=(48, 52, 90))
        d.rectangle([x, y + int(28 * s), x + ww, y + int(42 * s)], fill=(48, 52, 90))
        d.text((x + int(18 * s), y + int(8 * s)), title, fill=(255, 255, 255), font=f(22 * s))
        for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            cx = x + ww - int((26 + i * 26) * s)
            d.ellipse([cx - 8 * s, y + 13 * s, cx + 8 * s, y + 29 * s], fill=c)
        for i, ln in enumerate(lines):
            d.text((x + int(24 * s), y + int((62 + i * 38) * s)), ln, fill=(40, 44, 70), font=f(24 * s))
    window(120, 110, 820, 520, "Lumen Remote - demo", [
        "Questo e' un desktop finto.", f"Frame numero: {n}", f"Monitor attivo: {mon}", "Prova a toccare e trascinare",
        "con il touchpad o il tocco diretto."])
    window(760, 330, 760, 460, "Blocco note", ["Ciao da Lumen!", "", "Scrivi con la tastiera del", "telefono: il testo arriva qui", "(nel terminale del mock)."])
    # contatore grande + pallina animata
    d.text((int(160 * s), int(700 * s)), f"{n:06d}", fill=(255, 255, 255), font=f(90 * s))
    bx = w / 2 + math.sin(n / 18) * w * 0.3
    by = h * 0.25 + math.cos(n / 11) * h * 0.1
    d.ellipse([bx - 26 * s, by - 26 * s, bx + 26 * s, by + 26 * s], fill=(255, 214, 102))
    # cursore finto nel frame (il client disegna il suo)
    return img


def jpeg(img, q):
    b = io.BytesIO()
    img.save(b, "JPEG", quality=q)
    return b.getvalue()


# ---------------------------------------------------------------- HTTP
def authed(req):
    return req.cookies.get("lumen_session") in SESSIONS


def need_auth(handler):
    async def w(req):
        if not authed(req):
            return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
        return await handler(req)
    return w


async def login(req):
    now = time.time()
    if now < FAILS["until"]:
        return web.json_response({"ok": False, "error": "rate_limited", "retry_after": int(FAILS["until"] - now) + 1}, status=429)
    try:
        body = await req.json()
    except Exception:
        body = {}
    if body.get("password") == PASSWORD:
        FAILS["n"] = 0
        tok = secrets.token_hex(16)
        SESSIONS.add(tok)
        r = web.json_response({"ok": True})
        r.set_cookie("lumen_session", tok, httponly=True, samesite="Strict", path="/")
        return r
    FAILS["n"] += 1
    if FAILS["n"] >= 4:
        FAILS["n"] = 0
        FAILS["until"] = now + 12
        return web.json_response({"ok": False, "error": "rate_limited", "retry_after": 12}, status=429)
    return web.json_response({"ok": False, "error": "bad_password"}, status=401)


async def session(req):
    return web.json_response({"ok": True}) if authed(req) else web.json_response({"ok": False}, status=401)


async def logout(req):
    SESSIONS.discard(req.cookies.get("lumen_session"))
    r = web.json_response({"ok": True})
    r.del_cookie("lumen_session")
    return r


def features():
    return {"audio": True, "clipboard": True, "files": True, "power": True, "sas": bool(ARGS.sas)}


@need_auth
async def info(req):
    return web.json_response({"version": "0.1.0-mock", "hostname": "PC-DEMO", "os": "Windows 11", "monitors": MONITORS,
                              "features": features(), "filesRoot": ""})


@need_auth
async def files(req):
    path = req.query.get("path", "") or "C:\\Users\\Luca"
    p = path.rstrip("\\") if len(path) > 3 else path
    if len(p) == 2:
        p += "\\"
    if p not in TREE:
        return web.json_response({"error": "not_found"}, status=404)
    entries = []
    for e in TREE[p]:
        if isinstance(e, tuple):
            entries.append({"name": e[0], "dir": False, "size": e[1], "mtime": NOW - hash(e[0]) % 9_000_000})
        else:
            entries.append({"name": e, "dir": True, "size": 0, "mtime": NOW - hash(e) % 9_000_000})
    for n in UPLOADED.get(p, ()):
        entries.append({"name": n, "dir": False, "size": 1234, "mtime": NOW})
    parent = None
    if len(p) > 3:
        parent = p.rsplit("\\", 1)[0]
        if len(parent) == 2:
            parent += "\\"
    return web.json_response({"path": p, "parent": parent, "entries": entries, "drives": ["C:\\", "D:\\"]})


@need_auth
async def download(req):
    name = req.query.get("path", "file.bin").replace("\\", "/").split("/")[-1]
    data = (f"Contenuto finto di {name}\n" * 200).encode()
    return web.Response(body=data, headers={"Content-Disposition": f'attachment; filename="{name}"', "Content-Type": "application/octet-stream"})


@need_auth
async def upload(req):
    d, name = req.query.get("dir", ""), req.query.get("name", "")
    if name.lower().startswith("big"):
        await req.read()
        return web.json_response({"error": "too_large"}, status=413)
    data = bytearray()
    async for chunk in req.content.iter_chunked(64 * 1024):
        data += chunk
        await asyncio.sleep(0.01)  # rallenta per vedere la barra
    up = UPLOADED.setdefault(d, set())
    if (name in up or name == "note.txt") and req.query.get("overwrite") != "1":
        return web.json_response({"error": "exists"}, status=409)
    up.add(name)
    print(f"[upload] {d}\\{name} ({len(data)} byte)")
    return web.json_response({"ok": True, "path": d + "\\" + name})


@need_auth
async def power(req):
    body = await req.json()
    print(f"[power] {body}")
    return web.json_response({"ok": True})


async def index(req):
    return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


@web.middleware
async def nocache(req, handler):
    r = await handler(req)
    r.headers.setdefault("Cache-Control", "no-cache")
    return r


# ---------------------------------------------------------------- WebSocket
async def ws_handler(req):
    if not authed(req):
        return web.Response(status=401)
    ws = web.WebSocketResponse(max_msg_size=0, heartbeat=20)
    await ws.prepare(req)
    cfg = {"monitor": 1, "fps": 15, "quality": 60, "maxWidth": 1600, "audio": False}
    st = {"seq": 0, "acked": 0, "cur": [0.5, 0.5], "manual": 0.0, "n": 0, "last_print": 0.0}
    await ws.send_json({"t": "hello", "version": "0.1.0-mock", "hostname": "PC-DEMO", "monitors": MONITORS, "active": 1,
                        "features": features(), "cfg": cfg})
    loop = asyncio.get_running_loop()

    async def frames():
        while not ws.closed:
            t0 = time.time()
            if st["seq"] - st["acked"] < 2:
                mon = next(m for m in MONITORS if m["id"] == cfg["monitor"])
                w = min(cfg["maxWidth"], mon["width"])
                h = int(w * mon["height"] / mon["width"])
                st["n"] += 1
                data = await loop.run_in_executor(None, lambda: jpeg(render(w, h, mon["id"], st["n"], None), cfg["quality"]))
                st["seq"] += 1
                await ws.send_bytes(struct.pack(">BBHHI", 1, mon["id"], w, h, st["seq"]) + data)
            await asyncio.sleep(max(0.005, 1 / cfg["fps"] - (time.time() - t0)))

    async def cursor():
        while not ws.closed:
            if time.time() - st["manual"] > 2.5:
                t = time.time()
                st["cur"] = [0.5 + 0.3 * math.sin(t * 0.8), 0.45 + 0.25 * math.cos(t * 0.6)]
            await ws.send_json({"t": "cur", "x": st["cur"][0], "y": st["cur"][1], "vis": True})
            await asyncio.sleep(1 / 30)

    async def audio():
        k = 0
        while not ws.closed:
            if cfg["audio"]:
                n = 4410
                pcm = b"".join(struct.pack("<hh", v, v) for v in (int(2500 * math.sin(2 * math.pi * 440 * (k + i) / 44100)) for i in range(n)))
                k += n
                await ws.send_bytes(struct.pack(">BBI", 2, 2, 44100) + pcm)
            await asyncio.sleep(0.1)

    tasks = [asyncio.create_task(frames()), asyncio.create_task(cursor()), asyncio.create_task(audio())]
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            m = json.loads(msg.data)
            t = m.get("t")
            if t == "ack":
                st["acked"] = max(st["acked"], m["seq"])
                continue
            if t == "ping":
                await ws.send_json({"t": "pong", "ts": m["ts"]})
                continue
            if t in ("move", "rel"):
                st["manual"] = time.time()
                if t == "move":
                    st["cur"] = [m["x"], m["y"]]
                else:
                    mon = next(mm for mm in MONITORS if mm["id"] == cfg["monitor"])
                    st["cur"] = [min(1, max(0, st["cur"][0] + m["dx"] / mon["width"])), min(1, max(0, st["cur"][1] + m["dy"] / mon["height"]))]
                if time.time() - st["last_print"] < 0.25:
                    continue
                st["last_print"] = time.time()
            print("[input]", json.dumps(m, ensure_ascii=False))
            if t == "cfg":
                for k in ("monitor", "fps", "quality", "maxWidth", "audio"):
                    if k in m:
                        cfg[k] = m[k]
                cfg["fps"] = max(1, min(30, int(cfg["fps"])))
                cfg["quality"] = max(10, min(95, int(cfg["quality"])))
                cfg["maxWidth"] = max(480, min(3840, int(cfg["maxWidth"])))
                await ws.send_json({"t": "cfg", "cfg": cfg})
                if "monitor" in m:
                    await ws.send_json({"t": "monitors", "list": MONITORS, "active": cfg["monitor"]})
            elif t == "clipget":
                await ws.send_json({"t": "clip", "text": "Appunti del PC (demo) " + time.strftime("%H:%M:%S")})
            elif t == "chat":
                async def reply(txt):
                    await asyncio.sleep(1)
                    await ws.send_json({"t": "chat", "text": "Ricevuto: " + txt, "from": "host"})
                asyncio.create_task(reply(m["text"]))
            elif t == "sas" and not ARGS.sas:
                await ws.send_json({"t": "error", "code": "sas_unsupported", "message": "SAS non disponibile"})
            elif t == "combo" and m.get("codes", [])[-1:] == ["KeyC"]:
                await ws.send_json({"t": "clip", "text": "Testo copiato sul PC con Ctrl+C"})
    finally:
        for tk in tasks:
            tk.cancel()
    return ws


def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--sas", action="store_true", help="simula features.sas=true")
    ARGS = ap.parse_args()
    app = web.Application(middlewares=[nocache], client_max_size=1024 ** 3)
    app.add_routes([
        web.get("/", index), web.post("/api/login", login), web.get("/api/session", session), web.post("/api/logout", logout),
        web.get("/api/info", info), web.get("/api/files", files), web.get("/api/download", download),
        web.post("/api/upload", upload), web.post("/api/power", power), web.get("/ws", ws_handler),
        web.static("/", WEB, show_index=False),
    ])
    print(f"Lumen Remote mock su http://{ARGS.host}:{ARGS.port}  (password: {PASSWORD})")
    web.run_app(app, host=ARGS.host, port=ARGS.port, print=None)


if __name__ == "__main__":
    main()
