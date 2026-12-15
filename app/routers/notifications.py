from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.notification import Notification, PushToken
from app.models.user import User
from app.routers.users import get_current_user

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class PushTokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=512)


def _out(n: Notification) -> dict:
    return {
        "id": n.id, "kind": n.kind, "title": n.title, "body": n.body,
        "read": n.read_at is not None, "created_at": n.created_at,
    }


@router.get("")
def list_notifications(limit: int = 30, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (
        db.query(Notification).filter(Notification.user_id == user.id)
        .order_by(Notification.id.desc()).limit(max(1, min(limit, 100))).all()
    )
    unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).count()
    return {"notifications": [_out(n) for n in rows], "unread": unread}


@router.post("/read-all")
def read_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).update(
        {Notification.read_at: datetime.now(timezone.utc)}, synchronize_session=False
    )
    db.commit()
    return {"message": "ok"}


@router.post("/push-token")
def register_push_token(data: PushTokenIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    existing = db.query(PushToken).filter(PushToken.token == data.token).first()
    if existing:
        existing.user_id = user.id  # same browser, maybe a different account now
    else:
        db.add(PushToken(user_id=user.id, token=data.token))
    db.commit()
    return {"message": "ok"}


@router.delete("/push-token")
def remove_push_token(data: PushTokenIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.query(PushToken).filter(PushToken.token == data.token, PushToken.user_id == user.id).delete()
    db.commit()
    return {"message": "ok"}
