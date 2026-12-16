from lumen_remote.auth import (
    RateLimiter,
    SessionStore,
    generate_password,
    hash_password,
    verify_password,
)


def test_password_roundtrip():
    rec = hash_password("correct horse battery")
    assert verify_password("correct horse battery", rec)
    assert not verify_password("wrong", rec)
    assert not verify_password("", rec)


def test_hash_is_salted():
    assert hash_password("same")["hash"] != hash_password("same")["hash"]


def test_verify_rejects_garbage_record():
    assert not verify_password("x", None)
    assert not verify_password("x", {"alg": "md5"})
    assert not verify_password("x", {"alg": "scrypt", "salt": "zz", "hash": "zz"})


def test_generated_password_shape():
    pw = generate_password()
    assert len(pw) == 19 and pw.count("-") == 3


def test_sessions():
    store = SessionStore(ttl=60)
    token = store.create()
    assert store.valid(token)
    assert not store.valid("nope") and not store.valid(None)
    store.revoke(token)
    assert not store.valid(token)


def test_sessions_expire():
    store = SessionStore(ttl=-1)
    assert not store.valid(store.create())


def test_rate_limiter_locks_and_escalates():
    now = [1000.0]
    rl = RateLimiter(clock=lambda: now[0])
    for _ in range(4):
        assert rl.fail("ip") == 0
    assert rl.fail("ip") == 30
    assert rl.retry_after("ip") == 30
    now[0] += 31
    assert rl.retry_after("ip") == 0
    for _ in range(4):
        rl.fail("ip")
    assert rl.fail("ip") == 60  # raddoppia


def test_rate_limiter_success_resets():
    rl = RateLimiter()
    for _ in range(3):
        rl.fail("ip")
    rl.success("ip")
    for _ in range(4):
        assert rl.fail("ip") == 0
