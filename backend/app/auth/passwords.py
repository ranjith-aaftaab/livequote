"""argon2id password hashing (argon2-cffi defaults: argon2id, RFC 9106 low-memory profile)."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_HASHER = PasswordHasher()
MIN_LENGTH = 12


class WeakPasswordError(ValueError):
    pass


def check_strength(password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise WeakPasswordError(f"Use at least {MIN_LENGTH} characters.")
    if password.strip() != password or len(set(password)) < 5:
        raise WeakPasswordError("This password is too simple.")


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return _HASHER.verify(stored, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# Used to spend the same time when the e-mail is unknown (no user enumeration by timing).
DUMMY_HASH = _HASHER.hash("not-a-real-password-for-timing")
