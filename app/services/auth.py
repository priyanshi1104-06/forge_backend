import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import ACCESS_TOKEN_MINUTES, BCRYPT_ROUNDS, JWT_ALGORITHM, JWT_SECRET, REFRESH_TOKEN_DAYS
from app.models.refresh_token import RefreshToken
from app.models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=BCRYPT_ROUNDS)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# ---------- access tokens (short-lived JWT) ----------

def create_access_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "type": "access",
        "exp": _now() + timedelta(minutes=ACCESS_TOKEN_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError:
        return None
    # Tokens issued before v2 have no "type"; they expire on their own, so accept them.
    if payload.get("type", "access") != "access" or "sub" not in payload:
        return None
    return payload


# ---------- refresh tokens (long-lived, random, stored hashed) ----------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_refresh_token(db: Session, user_id: int) -> str:
    token = secrets.token_urlsafe(48)
    db.add(RefreshToken(
        user_id=user_id,
        token_hash=_hash_token(token),
        expires_at=_now() + timedelta(days=REFRESH_TOKEN_DAYS),
    ))
    db.commit()
    return token


def issue_tokens(db: Session, user: User) -> dict:
    return {
        "access_token": create_access_token(user.id),
        "refresh_token": create_refresh_token(db, user.id),
        "token_type": "bearer",
        "user": user,
    }


def _revoke_all(db: Session, user_id: int) -> None:
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({RefreshToken.revoked_at: _now()}, synchronize_session=False)
    db.commit()


def rotate_refresh_token(db: Session, token: str) -> Optional[dict]:
    """Swap a valid refresh token for a new pair. Returns None if the token is no good.

    If an already-revoked token is presented, someone may have stolen it, so every
    session of that user is revoked (reuse detection).
    """
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == _hash_token(token)).first()
    if row is None:
        return None
    if row.revoked_at is not None:
        _revoke_all(db, row.user_id)
        return None
    if row.expires_at <= _now():
        return None

    row.revoked_at = _now()
    db.commit()
    user = db.query(User).filter(User.id == row.user_id).first()
    if user is None:
        return None
    return issue_tokens(db, user)


def revoke_refresh_token(db: Session, token: str) -> None:
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == _hash_token(token)).first()
    if row is not None and row.revoked_at is None:
        row.revoked_at = _now()
        db.commit()
