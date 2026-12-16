"""Prova end-to-end: Chrome headless (formato telefono) contro un server Lumen vero.

Uso:  python tools/e2e_browser.py http://127.0.0.1:7792 <password> [cartella-screenshot]

Verifica login, arrivo dei frame sul canvas, assenza di errori in console e che un trascinamento
con un dito in modalita' touchpad sposti davvero il cursore di questo PC (poi lo rimette a posto).
Non fa click.
"""

import asyncio
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from ctypes import wintypes as wt
from pathlib import Path

import aiohttp

CHROME = os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
PORT = 9333


def cursor() -> tuple[int, int]:
    pt = wt.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


class Cdp:
    def __init__(self, ws):
        self.ws, self.n, self.events = ws, 0, []
        self.waiters: dict[int, asyncio.Future] = {}

    async def pump(self):
        async for msg in self.ws:
            data = json.loads(msg.data)
            if "id" in data and data["id"] in self.waiters:
                self.waiters.pop(data["id"]).set_result(data)
            else:
                self.events.append(data)

    async def call(self, method, **params):
        self.n += 1
        fut = asyncio.get_running_loop().create_future()
        self.waiters[self.n] = fut
        await self.ws.send_str(json.dumps({"id": self.n, "method": method, "params": params}))
        res = await asyncio.wait_for(fut, 20)
        if "error" in res:
            raise RuntimeError(f"{method}: {res['error']}")
        return res.get("result", {})

    async def js(self, expr):
        r = await self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"]["text"] + " " + json.dumps(r["exceptionDetails"].get("exception", {}))[:300])
        return r["result"].get("value")


async def main(base: str, password: str, shots: Path) -> int:
    shots.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="lumen-e2e-")
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}",
                               f"--user-data-dir={profile}", "--no-first-run", "--disable-gpu",
                               "--window-size=390,844", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failures: list[str] = []

    def check(ok: bool, label: str):
        print(("OK   " if ok else "FAIL ") + label)
        if not ok:
            failures.append(label)

    try:
        targets = None
        for _ in range(40):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                if any(t["type"] == "page" for t in targets):
                    break
            except OSError:
                pass
            await asyncio.sleep(0.5)
        page = next(t for t in targets if t["type"] == "page")

        async with aiohttp.ClientSession() as http, http.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=0) as ws:
            cdp = Cdp(ws)
            pump = asyncio.create_task(cdp.pump())
            for domain in ("Runtime", "Log", "Page"):
                await cdp.call(f"{domain}.enable")
            await cdp.call("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=2, mobile=True)
            await cdp.call("Emulation.setTouchEmulationEnabled", enabled=True)
            await cdp.call("Page.navigate", url=base)
            await asyncio.sleep(2)

            check(await cdp.js("!document.querySelector('#login').hidden"), "schermata di login visibile")
            await cdp.js(f"(() => {{ const i = document.querySelector('#pw'); i.value = {json.dumps(password)};"
                         " i.dispatchEvent(new Event('input', {bubbles:true})); document.querySelector('#login-btn').click(); })()")
            await asyncio.sleep(4)

            check(await cdp.js("document.querySelector('#login').hidden"), "login riuscito (schermata di login nascosta)")
            size = await cdp.js("({w: document.querySelector('#screen').width, h: document.querySelector('#screen').height})")
            check(size["w"] > 100 and size["h"] > 100, f"canvas disegnato {size['w']}x{size['h']}")
            varied = await cdp.js("""(() => { const c = document.querySelector('#screen'); const x = c.getContext('2d');
                const d = x.getImageData(0, 0, Math.min(c.width, 400), Math.min(c.height, 400)).data;
                const seen = new Set(); for (let i = 0; i < d.length; i += 400) seen.add(d[i] + ',' + d[i+1] + ',' + d[i+2]);
                return seen.size; })()""")
            check(varied > 5, f"il canvas contiene un'immagine vera ({varied} colori campionati)")
            await asyncio.sleep(3)
            fps = await cdp.js("document.querySelector('#st-fps') ? document.querySelector('#st-fps').textContent : null")
            print(f"     fps mostrati: {fps}")

            shot = await cdp.call("Page.captureScreenshot", format="png")
            import base64
            (shots / "live-session.png").write_bytes(base64.b64decode(shot["data"]))

            # Trascinamento con un dito (touchpad): deve muovere il cursore reale, senza cliccare.
            before = cursor()
            await cdp.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": 100, "y": 400}])
            for i in range(1, 11):
                await cdp.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": 100 + i * 10, "y": 400 + i * 5}])
                await asyncio.sleep(0.05)
            await cdp.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
            await asyncio.sleep(0.6)
            after = cursor()
            moved = abs(after[0] - before[0]) + abs(after[1] - before[1])
            check(moved > 20, f"il trascinamento muove il cursore del PC ({before} -> {after})")
            ctypes.windll.user32.SetCursorPos(*before)

            errors = [e for e in cdp.events
                      if (e.get("method") == "Runtime.exceptionThrown")
                      or (e.get("method") == "Runtime.consoleAPICalled" and e["params"]["type"] == "error")]
            check(not errors, f"nessun errore JavaScript in console ({len(errors)})")
            for e in errors[:3]:
                print("     ", json.dumps(e)[:300])
            pump.cancel()
    finally:
        chrome.terminate()

    print(f"\n{'TUTTO OK' if not failures else str(len(failures)) + ' controlli falliti'}")
    return 1 if failures else 0


if __name__ == "__main__":
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(tempfile.gettempdir()) / "lumen-e2e-shots"
    raise SystemExit(asyncio.run(main(sys.argv[1], sys.argv[2], out)))
