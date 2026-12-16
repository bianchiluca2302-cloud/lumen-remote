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
| **Auto keyboard** | Opens by itself on tap when a text field is focused on the PC (switch in the menu) |
| **Tray icon** | Green = connected, yellow = ready, red = unreachable; notifies on connect; right-click menu |
| **PC panel** | Glass-style window: who is connected (with disconnect), QR to connect the phone, password, settings, diagnostics |
| **Updates** | Button in the phone menu and in the panel; up-arrow badge when a new version exists |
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

## PC panel and tray icon

The installer starts an icon next to the clock (`lumen tray`). One click opens or hides the **panel**; right-click shows a menu with connected devices, "Disconnect all", copy address, show password, diagnostics and service restart. If you closed it, find it in the Start menu ("Lumen Remote"). `lumen panel` opens the panel on its own.

In *Connect the phone* a sphere made of pixels floats over a white sheet: tap it and, seen from above, it becomes the QR code to scan. *Settings* has the port, number of connections, files folder, power actions, and updates.

The panel runs in Google Chrome (a window without browser bars). The service must be on the latest code (`Aggiorna-servizio.bat`, or run `Installa-Lumen.bat` again) to show who is connected and for the auto keyboard.

## Updates

The phone menu and the panel have an **Updates** button: it checks the latest GitHub release and, when Lumen is installed as a service with `Installa-Lumen.bat`, downloads the package, verifies its SHA-256 and installs it (the service restarts, the phone reconnects). The repository is currently private, so the check does not work until it is made public. To get the new interface on the phone right away, including from the Home Screen icon, use **Reload the app** in the same menu.

## iPhone in landscape

A web page cannot hide Safari's toolbar. For full screen tap *Share → Add to Home Screen* and open Lumen from the icon.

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

- Host-to-phone chat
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
