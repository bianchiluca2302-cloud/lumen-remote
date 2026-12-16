# Changelog

## 0.1.0 - unreleased

First public version.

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
