"""Phase 2 API tests: progress, routines, check-ins, coach chat, notifications, daily job.

Run against forge-dev (never prod):  python -m pytest -q
"""
import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

import app.routers.coach as coach_router
from app.database import SessionLocal
from app.services import jobs
from main import app

client = TestClient(app)


def _user():
    email = f"test_{uuid.uuid4().hex[:10]}@forge-test.dev"
    r = client.post("/auth/signup", json={"name": "Tester", "email": email, "password": "secret123"})
    assert r.status_code == 200, r.text
    body = r.json()
    return body["user"]["id"], {"Authorization": f"Bearer {body['access_token']}"}


def _workout(h, d, exercises=()):
    w = client.post("/workouts/", headers=h, json={"date": str(d), "duration_mins": 40}).json()
    for name, sets, reps, kg in exercises:
        r = client.post("/exercises/", headers=h, json={
            "session_id": w["id"], "name": name, "sets": sets, "reps": reps, "weight_kg": kg})
        assert r.status_code == 200, r.text
    return w


def test_streak_calendar_and_week():
    _, h = _user()
    today = date.today()
    for i in range(3):  # yesterday, 2 and 3 days ago
        _workout(h, today - timedelta(days=i + 1), [("Squat", 3, 5, 100)])
    o = client.get("/progress/overview", headers=h).json()
    assert o["streak"]["current"] == 3
    assert o["streak"]["at_risk"] is True
    assert o["streak"]["trained_today"] is False
    _workout(h, today, [("Squat", 3, 5, 100)])
    o = client.get("/progress/overview", headers=h).json()
    assert o["streak"]["current"] == 4 and o["streak"]["at_risk"] is False
    assert any(c["date"] == str(today) for c in o["calendar"])
    assert o["week"]["this_week"]["workouts"] >= 1
    assert o["checkin"]["due"] is True and "unread" in o and o["name"]


def test_volume_and_pr_history_and_pr_alert():
    _, h = _user()
    today = date.today()
    _workout(h, today - timedelta(days=7), [("Bench Press", 3, 8, 60)])
    w = client.post("/workouts/", headers=h, json={"date": str(today)}).json()
    r = client.post("/exercises/", headers=h, json={
        "session_id": w["id"], "name": "Bench Press", "sets": 3, "reps": 5, "weight_kg": 70})
    assert r.json()["new_pr"] is True

    vol = client.get("/progress/volume?weeks=4", headers=h).json()
    assert len(vol) == 4 and vol[-1]["volume_kg"] == 3 * 5 * 70
    assert client.get("/progress/lifts", headers=h).json() == ["Bench Press"]
    hist = client.get("/progress/lifts/Bench Press/history", headers=h).json()
    assert [p["weight_kg"] for p in hist] == [60, 70]
    assert hist[1]["is_pr"] is True

    n = client.get("/notifications", headers=h).json()
    assert n["unread"] == 1 and n["notifications"][0]["kind"] == "pr"
    client.post("/notifications/read-all", headers=h)
    assert client.get("/notifications", headers=h).json()["unread"] == 0


def test_routines_crud_and_isolation():
    _, h = _user()
    _, other = _user()
    r = client.post("/routines", headers=h, json={"name": "Push Day", "exercises": [
        {"name": "Bench Press", "sets": 4, "reps": 8, "weight_kg": 60},
        {"name": "Overhead Press", "sets": 3, "reps": 10},
    ]})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    assert [e["name"] for e in r.json()["exercises"]] == ["Bench Press", "Overhead Press"]
    r = client.put(f"/routines/{rid}", headers=h, json={"name": "Push A", "exercises": [{"name": "Dips"}]})
    assert r.json()["name"] == "Push A" and len(r.json()["exercises"]) == 1
    assert client.get("/routines", headers=other).json() == []
    assert client.delete(f"/routines/{rid}", headers=other).status_code == 404
    assert client.delete(f"/routines/{rid}", headers=h).status_code == 200


def test_checkins_bmi_and_dob():
    _, h = _user()
    s = client.get("/checkins/summary", headers=h).json()
    assert s["due"] is True and s["bmi"] is None
    r = client.post("/checkins", headers=h, json={"weight_kg": 70, "height_cm": 175})
    assert r.status_code == 200 and r.json()["bmi"] == 22.9
    r = client.post("/checkins", headers=h, json={"weight_kg": 72})  # same day: replaces, keeps height
    assert r.json()["height_cm"] == 175 and r.json()["weight_kg"] == 72
    assert len(client.get("/checkins", headers=h).json()) == 1
    s = client.get("/checkins/summary", headers=h).json()
    assert s["due"] is False and s["category"] == "Normal"
    assert client.get("/users/profile", headers=h).json()["weight_kg"] == 72

    dob = date(date.today().year - 25, 1, 1)
    p = client.put("/users/profile", headers=h, json={"date_of_birth": str(dob)}).json()
    assert p["age"] in (24, 25) and p["date_of_birth"] == str(dob)
    assert client.put("/users/profile", headers=h, json={"date_of_birth": "2024-01-01"}).status_code == 422


def test_coach_chat(monkeypatch):
    seen = {}

    def fake_reply(system, history):
        seen["system"], seen["history"] = system, history
        return "Do 3x5 squats."

    monkeypatch.setattr(coach_router, "coach_reply", fake_reply)
    _, h = _user()
    _workout(h, date.today(), [("Squat", 3, 5, 100)])
    r = client.post("/coach/messages", headers=h, json={"content": "What next?"})
    assert r.status_code == 200, r.text
    assert r.json()["reply"]["content"] == "Do 3x5 squats."
    assert "Squat 3x5 @ 100kg" in seen["system"]
    assert seen["history"][-1] == {"role": "user", "content": "What next?"}

    client.post("/coach/messages", headers=h, json={"content": "And after?"})
    assert len(seen["history"]) == 3  # previous Q + A + new Q
    msgs = client.get("/coach/messages", headers=h).json()
    assert [m["role"] for m in msgs["messages"]] == ["user", "assistant", "user", "assistant"]
    assert msgs["remaining_today"] == coach_router.COACH_MESSAGES_PER_DAY - 2
    client.delete("/coach/messages", headers=h)
    assert client.get("/coach/messages", headers=h).json()["messages"] == []


def test_daily_job_sends_once():
    uid, h = _user()
    today = date.today()
    _workout(h, today - timedelta(days=1), [("Squat", 3, 5, 100)])
    _workout(h, today - timedelta(days=2), [("Squat", 3, 5, 100)])
    db = SessionLocal()
    try:
        jobs.run_daily(db, today)
        jobs.run_daily(db, today)  # second run must not duplicate
    finally:
        db.close()
    kinds = sorted(n["kind"] for n in client.get("/notifications", headers=h).json()["notifications"])
    assert kinds == ["checkin", "streak"]


def test_push_token_register():
    _, h = _user()
    tok = "fcm-test-" + uuid.uuid4().hex
    assert client.post("/notifications/push-token", headers=h, json={"token": tok}).status_code == 200
    assert client.post("/notifications/push-token", headers=h, json={"token": tok}).status_code == 200
    assert client.request("DELETE", "/notifications/push-token", headers=h, json={"token": tok}).status_code == 200
