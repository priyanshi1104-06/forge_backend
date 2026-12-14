from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.profile import UserProfile
from app.models.user import User
from app.schemas.user import AuthResponse, RefreshRequest, UserCreate, UserLogin
from app.services.auth import (
    hash_password,
    issue_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def _find_by_email(db: Session, email: str):
    return db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()


@router.post("/signup", response_model=AuthResponse)
def signup(user: UserCreate, db: Session = Depends(get_db)):
    if _find_by_email(db, user.email):
        raise HTTPException(status_code=400, detail="Email already registered")

    new_user = User(
        name=user.name,
        email=user.email.strip().lower(),
        hashed_password=hash_password(user.password),
    )
    db.add(new_user)
    db.flush()
    db.add(UserProfile(user_id=new_user.id))
    db.commit()
    db.refresh(new_user)

    return issue_tokens(db, new_user)


@router.post("/login", response_model=AuthResponse)
def login(user: UserLogin, db: Session = Depends(get_db)):
    db_user = _find_by_email(db, user.email)
    if not db_user or not verify_password(user.password, db_user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return issue_tokens(db, db_user)


@router.post("/refresh", response_model=AuthResponse)
def refresh(data: RefreshRequest, db: Session = Depends(get_db)):
    tokens = rotate_refresh_token(db, data.refresh_token)
    if tokens is None:
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    return tokens


@router.post("/logout")
def logout(data: RefreshRequest, db: Session = Depends(get_db)):
    revoke_refresh_token(db, data.refresh_token)
    return {"message": "Logged out"}
