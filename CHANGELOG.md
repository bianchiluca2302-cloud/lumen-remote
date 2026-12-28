# Changelog

## 0.1.9

- Phone: the sign-in form now has a visible user field and no longer focuses the password by itself, so saved passwords can be suggested when you tap it
- Server: its memory now stays in RAM. When the PC was short of memory Windows moved the idle server to the page file, and with a page file on a busy hard disk the phone could show a blank page for many seconds

## 0.1.8

- Phone: the automatic keyboard opens only when the focus on the PC moves into a text field; tapping the screen no longer opens it (not even for a moment), and the `focuscheck` message has been removed

## 0.1.7

- Service: on PCs installed with `Installa-Lumen.bat` the service still failed with error 1053 ("No module named 'servicemanager'"): `pythonservice.exe` in the root of the environment cannot find the installed packages. It is now copied to `venv\Scripts` with its DLLs and registered from there
- Installer zip: the wheel no longer contains a leftover module from a previous build

## 0.1.6

- Service: on PCs installed with `Installa-Lumen.bat` the service never started ("servizio Lumen: stopped") because `pythonservice.exe` in the Lumen environment could not find the Python DLLs (error C0000135); `lumen service install` now copies them next to it
- Service install: the firewall rule and the tray icon are set up even if the service fails to start, the error is shown and the administrator window waits for Enter instead of closing
- Installer zip: added `Ripara-Lumen.bat` (finishes a half-done installation) and `Ripara-Servizio.bat` (fixes the stopped service on 0.1.0-0.1.5 without reinstalling)

## 0.1.5

- Service: when the PC starts before Tailscale is ready, the service now waits (up to 3 minutes) for the Tailscale address instead of listening only on this PC until the next restart, which made the phone unable to connect

## 0.1.4

- PC panel: after the tray program restarts, a leftover panel window (its buttons dead) is replaced by a fresh one instead of being shown again
- PC panel: restarting the service (from the panel or the tray menu) or installing an update reloads the panel view; the tray program also restarts itself if the service was updated to a newer version

## 0.1.3

- Update check: if Windows' certificate store cannot verify GitHub ("CERTIFICATE_VERIFY_FAILED"), the check retries with the bundled certifi certificates instead of failing

## 0.1.2

- PC panel: if Chrome puts its own title bar back (after a resize, on a slow PC, when reopening from the tray icon) the panel now notices and clips it again within a fraction of a second, instead of waiting for a maximize

## 0.1.1

- PC panel: maximize now makes the page fill the work area (no empty strip on top) and restores to the previous place; the Chrome title bar is clipped while the window is still hidden, so it no longer flashes when the panel opens
- Release workflow also publishes the `.whl.sha256` file that the in-app "Update" button needs

## 0.1.0 - unreleased

First public version.

- PC panel (`lumen panel`, opened from the tray icon): Prism-style glass window with its own title bar (Chrome frame clipped away), connected devices with disconnect, settings, diagnostics, updates; tray right-click menu drawn as glass
- Connect page: pixel sphere that becomes the QR code when seen from above (only dark modules are cubes, light ones are holes, corners printed on the sheet)
- Phone: keyboard opens on first tap (iOS), "Reload the app" button, hint to use the Home Screen icon for full screen in landscape
- Panel: up-arrow badge and Updates card (check, download and install) via the local control channel

- New app icon ("Light" design) for the PWA, the login screen and the PC
- Keyboard opens by itself when a text field is focused on the PC (Windows UI Automation, `textfocus` message); iOS-safe via `inputmode`; can be switched off in the menu
- Tray icon on the PC (`lumen tray`, started at logon by the installer): green = someone connected, yellow = ready, red = not reachable; notifies when someone connects. Server publishes its state in a read-only status file

- Update button in the app menu: checks the latest GitHub release and, when Lumen runs as a service, downloads the wheel, verifies its SHA-256 and installs it (`GET/POST /api/update`)
- `lumen password --show` / `--remember`: the password can be viewed again on the PC (DPAPI-encrypted copy in the user profile, never copied to the service config); Start menu shortcut "Lumen Remote - Mostra password"
- Login form is saved by iCloud Keychain / password managers (real username field, navigation after login)
- Keyboard bar: Windows, browser and editing shortcuts (Alt+Tab, Alt+F4, Win+D/E/R/V/I, Task Manager, screenshot, tabs, zoom, redo, save, find), Start, Backspace, Enter, Insert, Menu, PrtSc

- Mobile web app: remote view, touchpad and direct-touch control, keyboard with special keys, clipboard, file manager with upload and download, multi-monitor, audio (optional), quality settings, power actions, chat, Italian and English, installable as PWA
- Server: password login with scrypt and rate limiting, WebSocket video with back-pressure, SendInput injection, Windows clipboard, path-checked file API
- `lumen` command: first-run setup with QR code, `password`, `config`, `autostart`, `--tailscale-https`
- Windows service (SYSTEM): login screen, lock screen, UAC and Ctrl+Alt+Del; automatic restart and following of the active desktop; file operations impersonate the signed-in user
- Guided `lumen setup`, `lumen doctor` and `lumen service ...` with automatic UAC elevation
- Distribution: pip/pipx package, `install.ps1`, PyInstaller exe build, GitHub Actions for tests and releases
