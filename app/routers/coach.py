from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.coach_message import CoachMessage
from app.models.exercise import Exercise
from app.models.record import PersonalRecord
from app.models.user import User
from app.models.workout import WorkoutSession
from app.routers.users import _get_or_create_profile, get_current_user
from app.services import stats
from app.services.ai import AIUnavailable, coach_reply

router = APIRouter(prefix="/coach", tags=["Coach"])

COACH_MESSAGES_PER_DAY = 30
HISTORY_FOR_AI = 20


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


def _start_of_today_utc() -> datetime:
    return datetime.combine(date.today(), time.min, tzinfo=timezone.utc)


def _context(db: Session, user: User) -> str:
    p = _get_or_create_profile(db, user)
    streak = stats.streak_info(db, user.id)
    week = stats.weekly_stats(db, user.id)["this_week"]

    workouts = (
        db.query(WorkoutSession).filter(WorkoutSession.user_id == user.id)
        .order_by(WorkoutSession.date.desc(), WorkoutSession.id.desc()).limit(8).all()
    )
    lines = []
    for w in workouts:
        ex = db.query(Exercise).filter(Exercise.session_id == w.id).all()
        ex_txt = ", ".join(f"{e.name} {e.sets}x{e.reps} @ {e.weight_kg:g}kg" for e in ex) or "no exercises logged"
        lines.append(f"- {w.date}: {ex_txt}" + (f" ({w.duration_mins} min)" if w.duration_mins else ""))

    prs = (
        db.query(PersonalRecord).filter(PersonalRecord.user_id == user.id)
        .order_by(PersonalRecord.max_weight_kg.desc()).limit(10).all()
    )
    pr_txt = ", ".join(f"{r.exercise_name} {r.max_weight_kg:g}kg" for r in prs) or "none yet"

    return f"""You are FORGE Coach, a friendly, direct strength and fitness coach inside the FORGE app.
Keep answers short and practical (under 180 words unless asked for detail). Use plain text, short lines, no tables.
Never give medical diagnoses; suggest a professional for pain, injury or health conditions.

About the user ({user.name}):
- Age: {p.current_age or 'unknown'}, weight: {p.weight_kg or 'unknown'} kg, height: {p.height_cm or 'unknown'} cm
- Goal: {p.fitness_goal or 'not set'}, experience: {p.experience_level or 'not set'}
- Current streak: {streak['current']} days (best {streak['best']}); trained today: {'yes' if streak['trained_today'] else 'no'}
- This week: {week['workouts']} workouts, {week['sets']} sets, {week['volume_kg']:g} kg volume
- Personal records: {pr_txt}
Recent workouts (newest first):
{chr(10).join(lines) or '- none logged yet'}
Today's date: {date.today()}."""


def _serialize(m: CoachMessage) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at}


@router.get("/messages")
def get_messages(limit: int = 50, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (
        db.query(CoachMessage).filter(CoachMessage.user_id == user.id)
        .order_by(CoachMessage.id.desc()).limit(max(1, min(limit, 200))).all()
    )
    used = db.query(CoachMessage).filter(
        CoachMessage.user_id == user.id, CoachMessage.role == "user",
        CoachMessage.created_at >= _start_of_today_utc(),
    ).count()
    return {
        "messages": [_serialize(m) for m in reversed(rows)],
        "remaining_today": max(0, COACH_MESSAGES_PER_DAY - used),
    }


@router.post("/messages")
def send_message(data: MessageIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    used = db.query(CoachMessage).filter(
        CoachMessage.user_id == user.id, CoachMessage.role == "user",
        CoachMessage.created_at >= _start_of_today_utc(),
    ).count()
    if used >= COACH_MESSAGES_PER_DAY:
        raise HTTPException(status_code=429, detail=f"Daily limit of {COACH_MESSAGES_PER_DAY} coach messages reached. Back tomorrow!")

    recent = (
        db.query(CoachMessage).filter(CoachMessage.user_id == user.id)
        .order_by(CoachMessage.id.desc()).limit(HISTORY_FOR_AI - 1).all()
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(recent)]
    history.append({"role": "user", "content": data.content.strip()})

    try:
        reply = coach_reply(_context(db, user), history)
    except AIUnavailable:
        raise HTTPException(status_code=503, detail="Coach is taking a breather. Try again in a minute.")

    q = CoachMessage(user_id=user.id, role="user", content=data.content.strip())
    a = CoachMessage(user_id=user.id, role="assistant", content=reply)
    db.add_all([q, a])
    db.commit()
    db.refresh(q)
    db.refresh(a)
    return {
        "user_message": _serialize(q),
        "reply": _serialize(a),
        "remaining_today": max(0, COACH_MESSAGES_PER_DAY - used - 1),
    }


@router.delete("/messages")
def clear_messages(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.query(CoachMessage).filter(CoachMessage.user_id == user.id).delete()
    db.commit()
    return {"message": "Chat cleared"}
