"""Boss authentication: scrypt password hashes, constant-time compare, lockout."""
import hashlib, hmac, os, secrets, datetime as dt
from . import db, config

def hash_password(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + salt.hex() + "$" + h.hex()

def verify_password(pw, stored):
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False

def bootstrap_boss():
    """Create/update the Boss from BOSS_USER/BOSS_PASSWORD env vars (the hash is stored, not the password)."""
    user, pw = config.env("BOSS_USER", "boss"), config.env("BOSS_PASSWORD")
    if not pw:
        return False
    row = db.q1("SELECT * FROM users WHERE username=?", (user,))
    if row is None:
        db.ex("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)", (user, hash_password(pw), "boss", db.now()))
    elif not verify_password(pw, row["password_hash"]):
        db.ex("UPDATE users SET password_hash=? WHERE id=?", (hash_password(pw), row["id"]))
    return True

def login(username, password):
    """Returns (user_dict|None, message)."""
    row = db.q1("SELECT * FROM users WHERE username=?", (username.strip(),))
    if row is None:
        hash_password("dummy")  # equalise timing
        return None, "Invalid credentials"
    if row["locked_until"] and row["locked_until"] > db.now():
        return None, "Account temporarily locked after repeated failures. Try again in a few minutes."
    if verify_password(password, row["password_hash"]):
        db.ex("UPDATE users SET failed_logins=0, locked_until='' WHERE id=?", (row["id"],))
        return row, "ok"
    fails = row["failed_logins"] + 1
    lock = (db.now_dt() + dt.timedelta(minutes=5)).isoformat(timespec="seconds") if fails >= 5 else ""
    db.ex("UPDATE users SET failed_logins=?, locked_until=? WHERE id=?", (0 if lock else fails, lock, row["id"]))
    return None, "Invalid credentials"
