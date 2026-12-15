"""Scheduled jobs, run by AWS EventBridge through the Lambda handler."""
import logging
from datetime import date
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.user import User
from app.routers.checkins import checkin_due
from app.services import stats
from app.services.notify import notify

log = logging.getLogger(__name__)


def warm(db: Session) -> dict:
    """Keep the function and its DB connection warm so the first real request is fast."""
    db.execute(text("SELECT 1"))
    return {"warm": True}


def run_daily(db: Session, today: Optional[date] = None) -> dict:
    """Decide which reminders to send. Safe to run more than once a day: each one has a dedupe key."""
    today = today or date.today()
    sent = {"streak": 0, "nudge": 0, "checkin": 0}
    for user in db.query(User).all():
        try:
            s = stats.streak_info(db, user.id, today)
            if s["at_risk"] and s["current"] >= 2:
                if notify(db, user.id, "streak", "Your streak ends today",
                          f"You're on a {s['current']}-day streak. One workout today keeps it alive.",
                          dedupe_key=f"streak:{user.id}:{today}"):
                    sent["streak"] += 1
            if s["days_since_last"] == 3:
                if notify(db, user.id, "nudge", "3 days off. Time to get back under the bar",
                          "Even a short session counts. Log one today.",
                          dedupe_key=f"nudge:{user.id}:{s['last_workout']}"):
                    sent["nudge"] += 1
            if checkin_due(db, user.id, today):
                if notify(db, user.id, "checkin", "Monthly body check-in",
                          "Log your weight to update your BMI trend.",
                          dedupe_key=f"checkin:{user.id}:{today:%Y-%m}"):
                    sent["checkin"] += 1
        except Exception as error:  # one bad user must not stop the rest
            db.rollback()
            log.warning("daily job failed for user %s: %r", user.id, error)
    return sent
