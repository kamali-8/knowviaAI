from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import uuid
from typing import Any, Optional

from fastapi import Header, HTTPException, status

from app.config import settings
from app.database import db

PBKDF2_ITERATIONS = 100_000


class AuthError(Exception):
    """Base authentication error."""


class DuplicatePasswordError(AuthError):
    """Raised when a user tries to register with a password already in use."""


class InvalidCredentialsError(AuthError):
    """Raised when login name/password do not match any profile."""


def normalize_name(raw_name: str) -> str:
    cleaned = " ".join(raw_name.split()).strip()
    if len(cleaned) < 2:
        raise AuthError("Name must be at least 2 characters long.")
    if len(cleaned) > 60:
        raise AuthError("Name must be 60 characters or fewer.")
    return cleaned


def validate_password(raw_password: str) -> str:
    if not raw_password or len(raw_password) < 4:
        raise AuthError("Password must be at least 4 characters long.")
    if len(raw_password) > 128:
        raise AuthError("Password must be 128 characters or fewer.")
    return raw_password


def compute_password_fingerprint(password: str) -> str:
    """
    Deterministic keyed HMAC-SHA256 fingerprint used only to enforce global
    password uniqueness without storing plaintext passwords.
    """
    secret = settings.auth_secret.encode("utf-8")
    return hmac.new(secret, password.encode("utf-8"), hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"{salt}:{digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_digest = stored_hash.split(":", 1)
    except ValueError:
        return False
    candidate_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return hmac.compare_digest(candidate_digest, expected_digest)


def _new_session_for_user(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=settings.SESSION_TTL_HOURS)
    ).isoformat()
    db.create_session(token=token, user_id=user_id, expires_at=expires_at)
    return token


def register_user(raw_name: str, raw_password: str) -> dict[str, Any]:
    name = normalize_name(raw_name)
    password = validate_password(raw_password)
    name_lower = name.lower()

    fingerprint = compute_password_fingerprint(password)
    if db.password_fingerprint_exists(fingerprint):
        raise DuplicatePasswordError(
            "This password is already used by another profile. "
            "Passwords must be unique — please choose a different password."
        )

    name_already_used = db.user_name_exists(name_lower)
    user_id = uuid.uuid4().hex
    pw_hash = hash_password(password)

    user = db.create_user(
        user_id=user_id,
        name=name,
        name_lower=name_lower,
        password_hash=pw_hash,
        password_fingerprint=fingerprint,
    )
    token = _new_session_for_user(user_id)

    notice: Optional[str] = None
    if name_already_used:
        notice = (
            f"Note: Another profile already uses the name '{name}'. "
            "That is allowed — your documents stay private and separate using your unique password."
        )

    return {
        "token": token,
        "user": user,
        "message": f"Profile created for '{name}'.",
        "notice": notice,
    }


def login_user(raw_name: str, raw_password: str) -> dict[str, Any]:
    name = normalize_name(raw_name)
    password = validate_password(raw_password)
    name_lower = name.lower()

    candidates = db.get_users_by_name_lower(name_lower)
    matched_user: Optional[dict[str, Any]] = None
    for candidate in candidates:
        if verify_password(password, candidate["password_hash"]):
            matched_user = candidate
            break

    if not matched_user:
        raise InvalidCredentialsError(
            "Invalid name or password. Please check your details or create a new profile."
        )

    token = _new_session_for_user(matched_user["id"])
    return {
        "token": token,
        "user": {
            "id": matched_user["id"],
            "name": matched_user["name"],
            "created_at": matched_user["created_at"],
        },
        "message": f"Welcome back, {matched_user['name']}!",
        "notice": None,
    }


def logout_token(token: str) -> None:
    if token:
        db.delete_session(token)


def extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    token = extract_bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in with your name and password to continue.",
        )

    record = db.get_session_user(token)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired or is invalid. Please sign in again.",
        )

    try:
        expires_at = datetime.fromisoformat(record["expires_at"])
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < datetime.now(timezone.utc):
            db.delete_session(token)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Your session has expired. Please sign in again.",
            )
    except HTTPException:
        raise
    except ValueError:
        pass

    return {
        "id": record["id"],
        "name": record["name"],
        "created_at": record["created_at"],
        "token": token,
    }
