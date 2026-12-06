"""scrypt password hashing (stdlib). Format: scrypt$n$r$p$salt_hex$hash_hex"""
from __future__ import annotations

import hashlib
import hmac
import secrets

N, R, P, DKLEN = 2 ** 14, 8, 1, 32


def hash_password(password: str) -> str:
    if len(password) < 10:
        raise ValueError("passwords must be at least 10 characters")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=DKLEN)
    return f"scrypt${N}${R}${P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    try:
        algo, n, r, p, salt_hex, hash_hex = (stored or "").split("$")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p),
                            dklen=len(hash_hex) // 2)
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


# Verified against when the email is unknown, so response time does not reveal which accounts exist.
DUMMY_HASH = "scrypt$16384$8$1$" + "00" * 16 + "$" + "00" * 32
