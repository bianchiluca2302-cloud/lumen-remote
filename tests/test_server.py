import asyncio
import json
import struct
import sys

import pytest
from aiohttp import WSMsgType
from aiohttp.test_utils import TestClient, TestServer

from lumen_remote.auth import hash_password
from lumen_remote.config import Config
from lumen_remote.server import create_app

PASSWORD = "test-password-123"


def run(coro):
    return asyncio.run(coro)


def make_config(root) -> Config:
    cfg = Config()
    cfg.password = hash_password(PASSWORD)
    cfg.files_root = str(root)
    return cfg


class Harness:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    async def __aenter__(self) -> TestClient:
        app, self.srv = create_app(self.cfg)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()
        return self.client

    async def __aexit__(self, *exc):
        await self.client.close()


async def login(client: TestClient, password: str = PASSWORD):
    return await client.post("/api/login", json={"password": password})


def test_protected_routes_need_login(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            for path in ("/api/info", "/api/files", "/api/download", "/ws"):
                r = await c.get(path)
                assert r.status == 401, path
            assert (await c.post("/api/power", json={"action": "lock"})).status == 401
            assert (await c.post("/api/upload?dir=x&name=y", data=b"z")).status == 401
            assert (await c.get("/api/session")).status == 401

    run(go())


def test_login_flow_and_security_headers(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            assert (await login(c, "wrong-password")).status == 401
            r = await login(c)
            assert r.status == 200 and (await r.json())["ok"] is True
            assert "lumen_session" in r.cookies
            assert r.cookies["lumen_session"]["httponly"]
            assert r.cookies["lumen_session"]["samesite"] == "Strict"
            assert (await c.get("/api/session")).status == 200
            info = await (await c.get("/api/info")).json()
            assert info["monitors"] and "features" in info
            assert "default-src 'self'" in r.headers["Content-Security-Policy"]
            assert r.headers["X-Content-Type-Options"] == "nosniff"
            await c.post("/api/logout")
            assert (await c.get("/api/session")).status == 401

    run(go())


def test_bad_login_bodies(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            assert (await c.post("/api/login", data=b"not json")).status == 400
            assert (await c.post("/api/login", json={"password": 5})).status == 400
            assert (await c.post("/api/login", json={})).status == 400
            assert (await c.post("/api/login", json={"password": "x" * 500})).status == 400

    run(go())


def test_rate_limit_blocks_even_correct_password(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            statuses = [(await login(c, f"bad-{i}")).status for i in range(5)]
            assert statuses[:4] == [401] * 4 and statuses[4] == 429
            r = await login(c)  # password giusta, ma l'IP e' bloccato
            body = await r.json()
            assert r.status == 429 and body["error"] == "rate_limited" and body["retry_after"] > 0

    run(go())


def test_files_upload_download(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.txt").write_text("ciao")

    async def go():
        async with Harness(make_config(tmp_path)) as c:
            await login(c)
            listing = await (await c.get("/api/files", params={"path": str(tmp_path)})).json()
            assert [e["name"] for e in listing["entries"]] == ["docs"]

            d = str(tmp_path / "docs")
            r = await c.post("/api/upload", params={"dir": d, "name": "new.bin"}, data=b"\x00\x01\x02")
            assert r.status == 200
            assert (tmp_path / "docs" / "new.bin").read_bytes() == b"\x00\x01\x02"
            assert not list((tmp_path / "docs").glob("*.lumen-part"))

            r = await c.post("/api/upload", params={"dir": d, "name": "new.bin"}, data=b"x")
            assert r.status == 409
            r = await c.post("/api/upload", params={"dir": d, "name": "new.bin", "overwrite": "1"}, data=b"x")
            assert r.status == 200

            r = await c.get("/api/download", params={"path": str(tmp_path / "docs" / "a.txt")})
            assert r.status == 200 and await r.read() == b"ciao"
            assert "attachment" in r.headers["Content-Disposition"]

            r = await c.post("/api/upload", params={"dir": d, "name": "../evil.txt"}, data=b"x")
            assert r.status == 400
            assert not (tmp_path / "evil.txt").exists()

    run(go())


def test_files_cannot_leave_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "secret.txt").write_text("nope")

    async def go():
        async with Harness(make_config(root)) as c:
            await login(c)
            assert (await c.get("/api/files", params={"path": str(tmp_path)})).status == 403
            assert (await c.get("/api/download", params={"path": str(tmp_path / "secret.txt")})).status == 403
            r = await c.post("/api/upload", params={"dir": str(tmp_path), "name": "x.txt"}, data=b"x")
            assert r.status == 403

    run(go())


def test_upload_size_limit(tmp_path):
    cfg = make_config(tmp_path)
    cfg.max_upload_mb = 1

    async def go():
        async with Harness(cfg) as c:
            await login(c)
            r = await c.post("/api/upload", params={"dir": str(tmp_path), "name": "big.bin"},
                             data=b"0" * (2 * 1024 * 1024))
            assert r.status == 413
            assert not (tmp_path / "big.bin").exists()
            assert not list(tmp_path.glob("*.lumen-part"))

    run(go())


def test_power_validation(tmp_path):
    cfg = make_config(tmp_path)
    cfg.allow_power = False

    async def go():
        async with Harness(cfg) as c:
            await login(c)
            assert (await c.post("/api/power", json={"action": "lock"})).status == 403

        cfg.allow_power = True
        async with Harness(cfg) as c:
            await login(c)
            assert (await c.post("/api/power", json={"action": "format-c"})).status == 400

    run(go())


@pytest.mark.skipif(sys.platform != "win32", reason="cattura schermo solo su Windows")
def test_websocket_streams_video_and_applies_cfg(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            await login(c)
            ws = await c.ws_connect("/ws")
            hello = json.loads((await asyncio.wait_for(ws.receive(), 10)).data)
            assert hello["t"] == "hello" and hello["monitors"] and hello["cfg"]["fps"] == 15

            await ws.send_str(json.dumps({"t": "cfg", "fps": 99, "quality": 1, "maxWidth": 800}))
            await ws.send_str(json.dumps({"t": "ping", "ts": 42}))

            got_frame = got_cfg = got_pong = got_small = False
            deadline = asyncio.get_running_loop().time() + 15
            while not (got_frame and got_cfg and got_pong and got_small) \
                    and asyncio.get_running_loop().time() < deadline:
                msg = await asyncio.wait_for(ws.receive(), 10)
                if msg.type == WSMsgType.BINARY:
                    kind, mon, w, h, seq = struct.unpack(">BBHHI", msg.data[:10])
                    assert kind == 1 and mon >= 1 and w > 0 and h > 0
                    assert msg.data[10:12] == b"\xff\xd8"  # inizio di un JPEG
                    # Un frame gia' in coda prima del cfg puo' avere la larghezza vecchia:
                    # dopo il cfg ne deve arrivare uno ridimensionato.
                    if got_cfg and w <= 800:
                        got_small = True
                    await ws.send_str(json.dumps({"t": "ack", "seq": seq}))
                    got_frame = True
                elif msg.type == WSMsgType.TEXT:
                    data = json.loads(msg.data)
                    if data["t"] == "cfg":
                        assert data["cfg"]["fps"] == 30 and data["cfg"]["quality"] == 10
                        got_cfg = True
                    elif data["t"] == "pong":
                        assert data["ts"] == 42
                        got_pong = True
            assert got_frame and got_cfg and got_pong and got_small
            await ws.close()

    run(go())


def test_websocket_rejects_foreign_origin(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            await login(c)
            r = await c.get("/ws", headers={"Origin": "https://evil.example", "Connection": "Upgrade",
                                            "Upgrade": "websocket", "Sec-WebSocket-Version": "13",
                                            "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ=="})
            assert r.status == 403

    run(go())


def test_foreign_host_header_is_rejected(tmp_path):
    """Anti DNS-rebinding: un nome di dominio qualsiasi non e' ammesso."""
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            r = await c.get("/api/session", headers={"Host": "evil.example.com"})
            assert r.status == 403
            r = await c.get("/api/session", headers={"Host": "pc-luca.tail1234.ts.net"})
            assert r.status == 401  # ammesso, ma non ha fatto il login
            r = await c.get("/api/session", headers={"Host": "mio-pc"})
            assert r.status == 401

    run(go())


def test_cross_origin_post_is_rejected(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            r = await c.post("/api/login", json={"password": PASSWORD}, headers={"Origin": "https://evil.example"})
            assert r.status == 403

    run(go())


def test_parallel_login_burst_cannot_bypass_lockout(tmp_path):
    """Molti tentativi in parallelo: solo i primi 5 vengono verificati, gli altri ricevono 429."""
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            rs = await asyncio.gather(*[login(c, f"wrong-{i}") for i in range(40)])
            codes = [r.status for r in rs]
            assert codes.count(401) <= 4 and codes.count(429) >= 35
            assert (await login(c)).status == 429  # anche con la password giusta, finche' e' bloccato

    run(go())


def test_api_responses_are_not_cached(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            await login(c)
            r = await c.get("/api/info")
            assert r.headers["Cache-Control"] == "no-store"

    run(go())


def test_control_local_only_and_forwarded_rejected(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            await login(c)
            assert (await c.get("/api/control")).status == 200  # il test client e' locale
            r = await c.get("/api/control", headers={"X-Forwarded-For": "100.1.2.3"})
            assert r.status == 403
            r = await c.post("/api/control", json={"action": "settings", "maxClients": 3, "allowPower": False})
            assert (await r.json())["ok"] is True
            r = await c.post("/api/control", json={"action": "settings", "port": 80})
            assert r.status == 400
    run(go())


def test_control_needs_login(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            assert (await c.get("/api/control")).status == 401
    run(go())


def test_control_kick_revokes_logins(tmp_path):
    async def go():
        async with Harness(make_config(tmp_path)) as c:
            await login(c)
            r = await c.post("/api/control", json={"action": "kick", "ip": "*"})
            assert (await r.json())["ok"] is True
            assert (await c.get("/api/session")).status == 401
    run(go())
