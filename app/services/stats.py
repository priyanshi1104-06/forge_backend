"""Workout statistics: streaks, calendar, weekly stats, volume trend, PR history."""
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.exercise import Exercise
from app.models.workout import WorkoutSession


def _workout_dates(db: Session, user_id: int) -> set:
    rows = db.query(WorkoutSession.date).filter(WorkoutSession.user_id == user_id).all()
    return {r[0] for r in rows}


def streak_info(db: Session, user_id: int, today: Optional[date] = None) -> dict:
    """Current streak = consecutive days with a workout, ending today or yesterday.

    A streak that ended yesterday is still "alive" today: you have until midnight to keep it.
    """
    today = today or date.today()
    days = _workout_dates(db, user_id)
    trained_today = today in days

    current = 0
    cursor = today if trained_today else today - timedelta(days=1)
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)

    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d

    last = max(days) if days else None
    return {
        "current": current,
        "best": best,
        "trained_today": trained_today,
        "at_risk": current > 0 and not trained_today,  # streak ends tonight unless you train
        "last_workout": last,
        "days_since_last": (today - last).days if last else None,
    }


def calendar_month(db: Session, user_id: int, year: int, month: int) -> list:
    start = date(year, month, 1)
    end = date(year + (month == 12), (month % 12) + 1, 1)
    rows = (
        db.query(WorkoutSession.date)
        .filter(WorkoutSession.user_id == user_id, WorkoutSession.date >= start, WorkoutSession.date < end)
        .all()
    )
    counts = defaultdict(int)
    for (d,) in rows:
        counts[d] += 1
    return [{"date": d, "workouts": n} for d, n in sorted(counts.items())]


def _exercises_between(db: Session, user_id: int, start: date, end: date):
    return (
        db.query(Exercise, WorkoutSession.date)
        .join(WorkoutSession, Exercise.session_id == WorkoutSession.id)
        .filter(WorkoutSession.user_id == user_id, WorkoutSession.date >= start, WorkoutSession.date < end)
        .all()
    )


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())  # Monday


def weekly_stats(db: Session, user_id: int, today: Optional[date] = None) -> dict:
    today = today or date.today()
    this_start = _week_start(today)
    last_start = this_start - timedelta(days=7)

    def summary(start: date) -> dict:
        end = start + timedelta(days=7)
        sessions = (
            db.query(WorkoutSession)
            .filter(WorkoutSession.user_id == user_id, WorkoutSession.date >= start, WorkoutSession.date < end)
            .all()
        )
        ex = _exercises_between(db, user_id, start, end)
        return {
            "week_start": start,
            "workouts": len(sessions),
            "minutes": sum(s.duration_mins or 0 for s in sessions),
            "sets": sum(e.sets for e, _ in ex),
            "volume_kg": round(sum(e.sets * e.reps * e.weight_kg for e, _ in ex), 1),
        }

    return {"this_week": summary(this_start), "last_week": summary(last_start)}


def volume_trend(db: Session, user_id: int, weeks: int = 12, today: Optional[date] = None) -> list:
    today = today or date.today()
    first = _week_start(today) - timedelta(days=7 * (weeks - 1))
    buckets = {first + timedelta(days=7 * i): {"volume_kg": 0.0, "workouts": set()} for i in range(weeks)}
    for e, d in _exercises_between(db, user_id, first, today + timedelta(days=1)):
        b = buckets[_week_start(d)]
        b["volume_kg"] += e.sets * e.reps * e.weight_kg
        b["workouts"].add(e.session_id)
    return [
        {"week_start": k, "volume_kg": round(v["volume_kg"], 1), "workouts": len(v["workouts"])}
        for k, v in sorted(buckets.items())
    ]


def lift_names(db: Session, user_id: int) -> list:
    rows = (
        db.query(Exercise.name)
        .join(WorkoutSession, Exercise.session_id == WorkoutSession.id)
        .filter(WorkoutSession.user_id == user_id)
        .distinct()
        .all()
    )
    return sorted({r[0] for r in rows}, key=str.lower)


def pr_history(db: Session, user_id: int, exercise_name: str) -> list:
    """Best weight per day for one lift, plus whether that day set a new all-time PR."""
    rows = (
        db.query(Exercise, WorkoutSession.date)
        .join(WorkoutSession, Exercise.session_id == WorkoutSession.id)
        .filter(WorkoutSession.user_id == user_id, Exercise.name.ilike(exercise_name))
        .order_by(WorkoutSession.date, Exercise.id)
        .all()
    )
    best_by_day = {}
    for e, d in rows:
        cur = best_by_day.get(d)
        if cur is None or e.weight_kg > cur["weight_kg"]:
            best_by_day[d] = {"date": d, "weight_kg": e.weight_kg, "reps": e.reps}
    out, running = [], None
    for d in sorted(best_by_day):
        point = best_by_day[d]
        point["is_pr"] = running is None or point["weight_kg"] > running
        running = max(running or 0, point["weight_kg"])
        out.append(point)
    return out
