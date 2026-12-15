"""In-app notifications, plus optional web push through Firebase Cloud Messaging.

Push is only attempted when FCM_SERVICE_ACCOUNT_JSON is set (the Firebase service
account key, as a JSON string). Without it, notifications still show in the in-app bell.
"""
import json
import logging
import os

import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.notification import Notification, PushToken

log = logging.getLogger(__name__)

FCM_SERVICE_ACCOUNT_JSON = os.getenv("FCM_SERVICE_ACCOUNT_JSON")
APP_URL = os.getenv("APP_URL", "")

_credentials = None


def _fcm_access_token():
    global _credentials
    if not FCM_SERVICE_ACCOUNT_JSON:
        return None, None
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    info = json.loads(FCM_SERVICE_ACCOUNT_JSON)
    if _credentials is None:
        _credentials = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/firebase.messaging"]
        )
    if not _credentials.valid:
        _credentials.refresh(Request())
    return _credentials.token, info["project_id"]


def send_push(db: Session, user_id: int, title: str, body: str) -> int:
    """Send a web push to every device the user registered. Returns how many were sent."""
    try:
        token, project_id = _fcm_access_token()
    except Exception as error:  # bad key etc. — never break the request because of push
        log.warning("FCM auth failed: %r", error)
        return 0
    if not token:
        return 0

    sent = 0
    for pt in db.query(PushToken).filter(PushToken.user_id == user_id).all():
        message = {
            "message": {
                "token": pt.token,
                "notification": {"title": title, "body": body},
                "webpush": {"fcm_options": {"link": APP_URL}} if APP_URL else {},
            }
        }
        try:
            r = httpx.post(
                f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send",
                headers={"Authorization": f"Bearer {token}"},
                json=message,
                timeout=10,
            )
            if r.status_code in (400, 404) and ("UNREGISTERED" in r.text or "INVALID_ARGUMENT" in r.text):
                db.delete(pt)  # device token is dead
                db.commit()
            elif r.is_success:
                sent += 1
        except Exception as error:
            log.warning("FCM send failed: %r", error)
    return sent


def notify(db: Session, user_id: int, kind: str, title: str, body: str, dedupe_key: str = None, push: bool = True):
    """Store a notification for the bell (once per dedupe_key) and push it if possible."""
    n = Notification(user_id=user_id, kind=kind, title=title, body=body, dedupe_key=dedupe_key)
    db.add(n)
    try:
        db.commit()
    except IntegrityError:  # already sent this one
        db.rollback()
        return None
    if push:
        send_push(db, user_id, title, body)
    return n
