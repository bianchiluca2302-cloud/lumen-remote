# Lumen Remote

**Control your Windows PC from your phone, over [Tailscale](https://tailscale.com). Open source, no session limits, no accounts, no cloud relay.**

Lumen Remote runs on the PC you want to control and serves a mobile-first web app. Open it in your phone's browser (or install it as an app), enter your password, and you see and control your PC: touch, keyboard, clipboard, files, audio, multiple monitors.

*Italiano: vedi [README.it.md](README.it.md).*

<p align="center">
  <img src="docs/screenshots/01-login.png" width="190" alt="Login">
  <img src="docs/screenshots/02-sessione-tastiera.png" width="190" alt="Session with special keys bar">
  <img src="docs/screenshots/03-menu.png" width="190" alt="Menu">
  <img src="docs/screenshots/04-file-manager.png" width="190" alt="File manager">
</p>

## Features

| | |
|---|---|
| **Remote view and control** | Live screen over WebSocket, pinch to zoom, pan |
| **Two touch modes** | Touchpad (relative cursor, tap/two-finger tap/two-finger scroll) and direct touch |
| **Keyboard** | Phone keyboard, Bluetooth keyboards, sticky Ctrl/Alt/Shift/Win, function keys, arrows, quick shortcuts (copy, paste, undo...) |
| **Clipboard** | Text both ways |
| **File transfer** | Browse the PC, download, upload with progress |
| **Multi-monitor** | Switch monitor from the menu |
| **Audio** | PC audio on your phone (optional extra, WASAPI loopback) |
| **Quality control** | Presets plus fps, JPEG quality, max resolution |
| **Power actions** | Lock, sleep, restart, shut down, sign out (with confirmation) |
| **Chat** | Message to the PC (shows as a pop-up) |
| **Installable PWA** | Add to Home Screen, full-screen, Italian and English UI |

## Why Tailscale

Your PC and phone talk directly over an encrypted WireGuard tunnel. Nothing is exposed to the internet and there is no third-party relay. Lumen listens **only on your Tailscale address** by default.

## Install (one click)

Download the installer zip, extract it and double-click **`Installa-Lumen.bat`**. It first lists everything it will install (Python for all users, Lumen in `C:\Program Files\LumenRemote`, Tailscale, service, firewall rule) and asks for confirmation, then does it all automatically: one administrator prompt, one Tailscale sign-in, and a random password shown once. Only your PC and your phone are needed. Build the zip yourself with `python tools/make_release.py`.

## Install (manual)

You need a Windows 10/11 PC with Python 3.10+, and Tailscale on both the PC and the phone.

```powershell
git clone https://github.com/bianchiluca2302-cloud/lumen-remote
cd lumen-remote
.\install.ps1 -Autostart
```

Or with pipx / pip:

```powershell
pipx install lumen-remote            # add [audio] for PC audio: pipx install "lumen-remote[audio]"
```

Or download `lumen.exe` from the Releases page (no Python needed).

## Use

```powershell
lumen
```

`lumen` starts a **guided setup** the first time: it checks Tailscale (and installs it with winget if you want), helps you pick a password, asks what the phone may do, installs the Windows service (one UAC prompt) and shows a QR code. You can rerun it any time with `lumen setup`, and check the health of everything with `lumen doctor`.

Useful commands:

```powershell
lumen setup                     # guided, step-by-step configuration
lumen doctor                    # diagnose problems and tell you how to fix them
lumen service install|status|start|stop|restart|uninstall
lumen run --tailscale-https     # also publish https://<pc>.<tailnet>.ts.net (needed for the clipboard API and "install as app")
lumen password                  # change the password
lumen autostart enable          # start when you sign in to Windows
lumen config --files-root any   # let the file manager see the whole disk (default: your user folder)
lumen config --no-power         # disable lock/restart/shutdown from the phone
```

### Windows Firewall

The installer can open the port **only to Tailscale addresses**:

```powershell
.\install.ps1 -Firewall      # run PowerShell as Administrator
```

### HTTPS and the clipboard

Browsers only expose the clipboard API and "Add to Home Screen" on secure origins. With `lumen run --tailscale-https` Lumen uses `tailscale serve` to give you a real HTTPS address inside your tailnet (enable HTTPS certificates once in the Tailscale admin console). Without HTTPS the clipboard still works through a paste box.

## What it cannot do (yet)

Be aware of these before relying on it:

- **Without the service**, the login screen, UAC prompts and Ctrl+Alt+Del are out of reach (a normal user process cannot see the secure desktop). Install the service (`lumen setup`) to get them.
- With the service, elevated windows accept input too, because Lumen runs as SYSTEM.
- Exclusive-fullscreen games may capture as black.
- Windows host only. No Wake-on-LAN, session recording, whiteboard or printing.
- Video is JPEG over WebSocket: great on a tailnet, not as efficient as H.264/WebRTC.

See [ROADMAP](#roadmap).

## Windows service

`lumen service install` (or the setup) registers an auto-start service that runs as SYSTEM and keeps a helper alive inside the session of whoever is at the PC (or the sign-in screen). That unlocks the login screen, lock screen, UAC prompts and Ctrl+Alt+Del. The helper follows the active desktop automatically and restarts when the user changes. **File manager, uploads and downloads run with the signed-in user's rights, not SYSTEM's.** Configuration moves to `%ProgramData%\LumenRemote` (readable only by SYSTEM and administrators).

## Security

Read [SECURITY.md](SECURITY.md). In short: password hashed with scrypt, per-IP lockout with growing delays, HttpOnly SameSite=Strict session cookie, strict CSP, path checks on every file operation, and listening only on the Tailscale interface by default. Use Tailscale ACLs to limit which devices can reach the port.

## Roadmap

- System tray icon with connection prompts and host-side chat
- H.264 / WebRTC video, dirty-rectangle updates
- Wake-on-LAN helper, session recording
- macOS and Linux hosts

## Development

```powershell
pip install -e ".[dev]"
pytest
ruff check src tests
```

The wire protocol between the web app and the server is documented in [PROTOCOL.md](PROTOCOL.md). See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT, see [LICENSE](LICENSE).
