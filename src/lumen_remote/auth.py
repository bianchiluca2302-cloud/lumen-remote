"""Password, sessioni e protezione dai tentativi a tappeto."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
MIN_PASSWORD_LEN = 8
SESSION_TTL = 7 * 24 * 3600


def hash_password(password: str) -> dict:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return {"alg": "scrypt", "n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P,
            "salt": salt.hex(), "hash": digest.hex()}


def verify_password(password: str, record: dict | None) -> bool:
    if not record or record.get("alg") != "scrypt":
        return False
    try:
        salt = bytes.fromhex(record["salt"])
        expected = bytes.fromhex(record["hash"])
        digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=int(record["n"]),
                                r=int(record["r"]), p=int(record["p"]), dklen=len(expected))
    except (KeyError, ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


def generate_password() -> str:
    """Password casuale leggibile, 16 caratteri a gruppi di 4."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"  # senza caratteri ambigui
    raw = "".join(secrets.choice(alphabet) for _ in range(16))
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


class SessionStore:
    """Sessioni in memoria: si perdono al riavvio del server, ed e' voluto."""

    def __init__(self, ttl: int = SESSION_TTL):
        self.ttl = ttl
        self._sessions: dict[str, float] = {}

    def create(self) -> str:
        self._purge()
        if len(self._sessions) >= 100:  # tieni solo le piu' recenti
            for t in sorted(self._sessions, key=self._sessions.get)[:len(self._sessions) - 99]:
                del self._sessions[t]
        token = secrets.token_urlsafe(32)
        self._sessions[token] = time.time() + self.ttl
        return token

    def valid(self, token: str | None) -> bool:
        if not token:
            return False
        exp = self._sessions.get(token)
        if exp is None:
            return False
        if exp < time.time():
            self._sessions.pop(token, None)
            return False
        return True

    def revoke(self, token: str | None) -> None:
        if token:
            self._sessions.pop(token, None)

    def revoke_all(self) -> None:
        self._sessions.clear()

    def _purge(self) -> None:
        now = time.time()
        for t in [t for t, exp in self._sessions.items() if exp < now]:
            del self._sessions[t]


class RateLimiter:
    """Dopo 5 password sbagliate l'indirizzo viene bloccato: 30 s, poi raddoppia fino a 15 minuti."""

    MAX_FAILS = 5
    BASE_LOCK = 30
    MAX_LOCK = 900

    def __init__(self, clock=time.time):
        self._clock = clock
        self._state: dict[str, dict] = {}

    def retry_after(self, key: str) -> int:
        st = self._state.get(key)
        if not st:
            return 0
        remaining = st["locked_until"] - self._clock()
        return max(0, int(remaining) + (1 if remaining % 1 else 0))

    def fail(self, key: str) -> int:
        """Registra un errore. Ritorna i secondi di blocco (0 se non ancora bloccato)."""
        if len(self._state) > 10_000:  # evita crescita illimitata
            now = self._clock()
            self._state = {k: v for k, v in self._state.items() if v["locked_until"] > now}
        st = self._state.setdefault(key, {"fails": 0, "locked_until": 0.0, "level": 0})
        st["fails"] += 1
        if st["fails"] >= self.MAX_FAILS:
            lock = min(self.BASE_LOCK * (2 ** st["level"]), self.MAX_LOCK)
            st["locked_until"] = self._clock() + lock
            st["level"] += 1
            st["fails"] = 0
            return lock
        return 0

    def success(self, key: str) -> None:
        self._state.pop(key, None)
