"""Password hashing, session tokens, secret encryption and filename safety. Stdlib + cryptography only."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path, PureWindowsPath

from cryptography.fernet import Fernet, InvalidToken

from .config import BACKEND_DIR, get_settings

# ---------- passwords (scrypt) ----------
_N, _R, _P = 2**14, 8, 1

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(dk).decode())

def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, dk_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        dk = hashlib.scrypt(password.encode(), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False

# Used to keep login timing similar for unknown accounts.
DUMMY_HASH = hash_password("not-a-real-password")

def password_problems(password: str) -> list[str]:
    problems = []
    if len(password) < 10:
        problems.append("Use at least 10 characters.")
    if password.lower() == password or password.upper() == password:
        problems.append("Mix upper and lower case letters.")
    if not re.search(r"\d", password):
        problems.append("Include at least one number.")
    return problems

# ---------- session tokens ----------
def new_token() -> str:
    return secrets.token_urlsafe(32)

def token_digest(token: str) -> str:
    """Only the SHA-256 digest of a session token is stored."""
    return hashlib.sha256(token.encode()).hexdigest()

# ---------- encryption for provider secrets ----------
_fernet: Fernet | None = None

def _load_key() -> bytes:
    s = get_settings()
    if s.app_encryption_key:
        return s.app_encryption_key.encode()
    if not s.is_dev:
        raise RuntimeError("APP_ENCRYPTION_KEY must be set outside development.")
    key_file = BACKEND_DIR / "data" / ".dev_encryption_key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        return key_file.read_bytes().strip()
    key = Fernet.generate_key()
    key_file.write_bytes(key)
    return key

def get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        _fernet = Fernet(_load_key())
    return _fernet

def reset_fernet() -> None:
    global _fernet
    _fernet = None

def encrypt_secret(value: str) -> str:
    return get_fernet().encrypt(value.encode()).decode()

def decrypt_secret(value: str) -> str | None:
    try:
        return get_fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return None

# ---------- file/path safety ----------
_SAFE = re.compile(r"[^A-Za-z0-9._ -]")

def safe_filename(name: str, default: str = "file") -> str:
    base = Path(name or "").name
    base = _SAFE.sub("_", base).strip(" .")
    return base[:120] or default

def storage_path(root: str, relative: str) -> Path:
    """Resolve an app-managed relative path and make sure it cannot escape the storage root."""
    root_p = Path(root).resolve()
    # Stored paths may use Windows separators even when opened on a Linux host.
    key = relative.replace("\\", "/")
    if key.startswith("/") or PureWindowsPath(key).drive:
        raise ValueError("Path must be relative to the storage root")
    p = (root_p / key).resolve()
    if root_p not in p.parents:
        raise ValueError("Path escapes storage root")
    return p
