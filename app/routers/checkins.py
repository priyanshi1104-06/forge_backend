from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.body_checkin import BodyCheckin
from app.models.profile import UserProfile
from app.models.user import User
from app.routers.users import get_current_user, _get_or_create_profile

router = APIRouter(prefix="/checkins", tags=["Body check-ins"])

CHECKIN_EVERY_DAYS = 30


def bmi_category(bmi: Optional[float]) -> Optional[str]:
    if bmi is None:
        return None
    if bmi < 18.5:
        return "Underweight"
    if bmi < 25:
        return "Normal"
    if bmi < 30:
        return "Overweight"
    return "Obese"


def _bmi(weight: float, height_cm: Optional[float]) -> Optional[float]:
    if not height_cm:
        return None
    return round(weight / (height_cm / 100) ** 2, 1)


class CheckinIn(BaseModel):
    weight_kg: float = Field(gt=20, le=400)
    height_cm: Optional[float] = Field(default=None, gt=80, le=260)


class CheckinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    date: date
    weight_kg: float
    height_cm: Optional[float]
    bmi: Optional[float]


def _latest(db: Session, user_id: int) -> Optional[BodyCheckin]:
    return (
        db.query(BodyCheckin).filter(BodyCheckin.user_id == user_id)
        .order_by(BodyCheckin.date.desc(), BodyCheckin.id.desc()).first()
    )


def checkin_due(db: Session, user_id: int, today: Optional[date] = None) -> bool:
    today = today or date.today()
    last = _latest(db, user_id)
    return last is None or (today - last.date).days >= CHECKIN_EVERY_DAYS


@router.get("", response_model=List[CheckinOut])
def list_checkins(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return (
        db.query(BodyCheckin).filter(BodyCheckin.user_id == user.id)
        .order_by(BodyCheckin.date, BodyCheckin.id).all()
    )


@router.get("/summary")
def checkin_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    last = _latest(db, user.id)
    profile = _get_or_create_profile(db, user)
    bmi = last.bmi if last else _bmi(profile.weight_kg, profile.height_cm) if profile.weight_kg else None
    return {
        "due": checkin_due(db, user.id),
        "last_date": last.date if last else None,
        "weight_kg": last.weight_kg if last else profile.weight_kg,
        "height_cm": (last.height_cm if last and last.height_cm else profile.height_cm),
        "bmi": bmi,
        "category": bmi_category(bmi),
    }


@router.post("", response_model=CheckinOut)
def create_checkin(data: CheckinIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    profile: UserProfile = _get_or_create_profile(db, user)
    height = data.height_cm or profile.height_cm  # adult height rarely changes, so reuse the last one
    today = date.today()

    # One check-in per day: a second one the same day replaces the first.
    c = db.query(BodyCheckin).filter(BodyCheckin.user_id == user.id, BodyCheckin.date == today).first()
    if c is None:
        c = BodyCheckin(user_id=user.id, date=today)
        db.add(c)
    c.weight_kg = data.weight_kg
    c.height_cm = height
    c.bmi = _bmi(data.weight_kg, height)

    profile.weight_kg = data.weight_kg
    if data.height_cm:
        profile.height_cm = data.height_cm
    db.commit()
    db.refresh(c)
    return c
