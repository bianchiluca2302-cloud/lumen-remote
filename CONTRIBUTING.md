# Contributing

Thanks for helping. Issues and pull requests are welcome, in English or Italian.

## Setup

```powershell
git clone https://github.com/bianchiluca2302-cloud/lumen-remote
cd lumen-remote
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
ruff check src tests
```

Run it against your own PC with `lumen` (first run asks for a password).

## Layout

- `src/lumen_remote/` - Python server: `server.py` (HTTP + WebSocket), `session.py` (one remote session), `capture.py`, `inputs.py`, `clipboard.py`, `files.py`, `power.py`, `audio.py`, `auth.py`, `cli.py`
- `src/lumen_remote/web/` - the web app: plain HTML, CSS and ES modules, no build step, no CDN
- `PROTOCOL.md` - the contract between web app and server. Change it first, then both sides
- `tests/` - pytest suite; the server tests start the real app and stream real frames
- `packaging/` - PyInstaller spec for the `.exe` builds

## Working on the web app

- `python tools/mock_server.py --port 8791` serves the web app with fake data (password `demo`), no PC control involved.
- `python tools/e2e_browser.py http://127.0.0.1:7792 <password>` drives headless Chrome (phone viewport) against a real running server. It moves the real cursor a little and restores it; it never clicks.

## Guidelines

- Keep the web app dependency-free: no npm, no frameworks, no external requests (it must work offline on a tailnet).
- Anything that touches files, power or input must stay behind the login and be covered by a test.
- Do not weaken the security defaults (Tailscale-only bind, CSP, rate limiting) without discussing it in an issue.
- Run `pytest` and `ruff check src tests` before opening a pull request.
- User-facing strings in the web app live in `web/js/i18n.js`; add Italian and English together.
