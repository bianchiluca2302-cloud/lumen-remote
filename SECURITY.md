# Security

Lumen Remote gives whoever logs in full control of the PC it runs on. Treat the password like the PC's own login.

## Model

- The server listens **only on the Tailscale address** (plus `127.0.0.1` when `--tailscale-https` is used). Binding to `0.0.0.0` prints a warning.
- Never forward the port to the public internet. Use Tailscale ACLs to restrict which devices can reach it.
- Authentication: one password, stored as a scrypt hash in `%APPDATA%\LumenRemote\config.json`. Sessions are random 256-bit tokens kept in memory (lost on restart) in an `HttpOnly; SameSite=Strict` cookie, valid 7 days.
- Brute force: 5 wrong passwords lock the address for 30 s, doubling each time up to 15 min. Every failed attempt also costs 0.5 s.
- The WebSocket checks the session cookie and the `Origin` header.
- The web app is served with a strict Content-Security-Policy (no inline scripts, no third-party origins).
- Every file operation is resolved to an absolute path and checked against the configured root (`--files-root`; default: your user folder). Upload names cannot contain path separators or reserved Windows names.
- Power actions can be disabled with `lumen config --no-power`.

## Service mode

- The service runs as SYSTEM, so anyone who logs in to Lumen can operate the secure desktop (sign-in, UAC). The password is therefore as sensitive as an administrator password: use a long one and Tailscale ACLs.
- File operations (browse, upload, download) impersonate the signed-in console user, so the phone never gains file access the person at the PC does not have. At the sign-in screen, with nobody signed in, the file manager is disabled.
- Config lives in `%ProgramData%\LumenRemote`, ACL limited to SYSTEM and Administrators. The Ctrl+Alt+Del request travels through a named event writable only by SYSTEM.
- Power actions run as SYSTEM in service mode; disable them with `lumen config --no-power` if you do not need them.

## Hardening notes

- Every install generates its own random password (about 79 bits); no password ships in the package. `lumen password` also updates the service.
- Login attempts are counted before verification, under a lock-free check, so parallel bursts cannot bypass the lockout; at most 2 scrypt verifications run at once.
- `Host` must be an IP, `localhost`, a dot-less name or `*.ts.net` (blocks DNS rebinding); state-changing requests with a foreign `Origin` are refused (CSRF).
- API responses are `no-store`; sessions are capped at 100 and the rate-limit table at 10 000 entries.
- **Service payload location:** the service runs Python code as SYSTEM. If that Python lives in a folder writable by a normal user (for example `%LOCALAPPDATA%\Programs\Python`), malware running as that user could replace files and gain SYSTEM. The installer therefore uses an all-users Python and a private environment in `C:\Program Files\LumenRemote`; `lumen doctor` warns when the running service uses a user-writable Python.
- Elevation helpers start in `System32`, so a hostile file in your current folder cannot be imported by the elevated process.

## Known limits

- Traffic between phone and PC is encrypted by Tailscale (WireGuard). With plain `http://` on the tailnet, the app layer itself is not TLS; use `--tailscale-https` if you want end-to-end TLS in the browser too.
- There is a single shared password, no per-device approval and no two-factor step. Tailscale's own device authorization and ACLs are your second layer.
- A compromised phone that is logged in has full control of the PC. Log out from the app menu when you hand the phone to someone.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's "Report a vulnerability" (private security advisory) on the repository. You will get a reply within a few days.
