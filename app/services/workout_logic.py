from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from app.models.record import PersonalRecord
from app.services.notify import notify


def _fmt(kg: float) -> str:
    return f"{kg:g}"


def update_pr(db: Session, user_id: int, exercise_name: str, weight_kg: float) -> bool:
    """Track the best weight per lift. Returns True when an existing PR was beaten."""
    existing = db.query(PersonalRecord).filter(
        PersonalRecord.user_id == user_id,
        PersonalRecord.exercise_name == exercise_name
    ).first()

    if not existing:
        db.add(PersonalRecord(user_id=user_id, exercise_name=exercise_name, max_weight_kg=weight_kg))
        db.commit()
        return False

    if weight_kg > existing.max_weight_kg:
        old = existing.max_weight_kg
        existing.max_weight_kg = weight_kg
        existing.achieved_at = func.now()
        db.commit()
        notify(
            db, user_id, "pr",
            f"New PR: {exercise_name}",
            f"{_fmt(weight_kg)} kg, up from {_fmt(old)} kg. Keep forging.",
        )
        return True
    return False
