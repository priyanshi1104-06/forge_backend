"""API tests. They run against whatever DATABASE_URL points to (use forge-dev, never prod).

Run from the forge_backend folder:  python -m pytest -q
"""
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _email() -> str:
    return f"test_{uuid.uuid4().hex[:10]}@forge-test.dev"


def _signup(email=None, password="secret123"):
    email = email or _email()
    r = client.post("/auth/signup", json={"name": "  Tester  ", "email": email, "password": password})
    assert r.status_code == 200, r.text
    return email, r.json()


def _auth(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_signup_returns_tokens_and_strips_name():
    _, body = _signup()
    assert body["access_token"] and body["refresh_token"]
    assert body["user"]["name"] == "Tester"


def test_signup_validation():
    r = client.post("/auth/signup", json={"name": "A", "email": _email(), "password": "123"})
    assert r.status_code == 422
    r = client.post("/auth/signup", json={"name": "   ", "email": _email(), "password": "secret123"})
    assert r.status_code == 422


def test_duplicate_email_case_insensitive():
    email, _ = _signup()
    r = client.post("/auth/signup", json={"name": "B", "email": email.upper(), "password": "secret123"})
    assert r.status_code == 400


def test_login_case_insensitive_and_wrong_password():
    email, _ = _signup()
    r = client.post("/auth/login", json={"email": email.upper(), "password": "secret123"})
    assert r.status_code == 200
    assert r.json()["refresh_token"]
    r = client.post("/auth/login", json={"email": email, "password": "wrong-pass"})
    assert r.status_code == 401


def test_me_requires_valid_token():
    assert client.get("/users/me").status_code == 401
    r = client.get("/users/me", headers={"Authorization": "Bearer nonsense"})
    assert r.status_code == 401


def test_refresh_rotation_and_reuse_detection():
    _, tokens = _signup()
    old_refresh = tokens["refresh_token"]

    r = client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert r.status_code == 200
    new_tokens = r.json()
    assert new_tokens["refresh_token"] != old_refresh
    assert client.get("/users/me", headers=_auth(new_tokens)).status_code == 200

    # Reusing the old (rotated) token is treated as theft: it fails and kills the new one too.
    assert client.post("/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}).status_code == 401


def test_refresh_token_is_not_an_access_token():
    _, tokens = _signup()
    r = client.get("/users/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert r.status_code == 401


def test_logout_revokes_refresh_token():
    _, tokens = _signup()
    assert client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]}).status_code == 200
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_calibration_flag():
    _, tokens = _signup()
    h = _auth(tokens)
    assert client.get("/users/profile", headers=h).json()["is_calibrated"] is False
    r = client.put("/users/profile", headers=h, json={"weight_kg": 70, "height_cm": 175})
    assert r.status_code == 200
    assert r.json()["is_calibrated"] is True
    assert client.put("/users/profile", headers=h, json={"weight_kg": -5}).status_code == 422
    assert client.put("/users/profile", headers=h, json={"weight_kg": None}).status_code == 422
    assert client.put("/users/profile", headers=h, json={"height_cm": None}).status_code == 422
    assert client.put("/users/profile", headers=h, json={"fitness_goal": "Strength"}).status_code == 200


def test_workout_with_exercises_can_be_deleted_and_prs_update():
    _, tokens = _signup()
    h = _auth(tokens)
    w = client.post("/workouts/", headers=h, json={"date": str(date.today()), "duration_mins": 45}).json()
    for kg in (60, 80):
        r = client.post("/exercises/", headers=h, json={
            "session_id": w["id"], "name": "Bench Press", "sets": 3, "reps": 8, "weight_kg": kg,
        })
        assert r.status_code == 200, r.text
    prs = client.get("/progress/prs", headers=h).json()
    assert prs[0]["max_weight_kg"] == 80

    assert client.delete(f"/workouts/{w['id']}", headers=h).status_code == 200
    assert client.get("/workouts/", headers=h).json() == []


def test_workouts_newest_first():
    _, tokens = _signup()
    h = _auth(tokens)
    client.post("/workouts/", headers=h, json={"date": "2026-01-01"})
    client.post("/workouts/", headers=h, json={"date": "2026-03-01"})
    dates = [w["date"] for w in client.get("/workouts/", headers=h).json()]
    assert dates == ["2026-03-01", "2026-01-01"]


def test_users_cannot_see_each_others_data():
    _, a = _signup()
    _, b = _signup()
    w = client.post("/workouts/", headers=_auth(a), json={"date": str(date.today())}).json()
    assert client.get(f"/exercises/{w['id']}", headers=_auth(b)).status_code == 404
    assert client.delete(f"/workouts/{w['id']}", headers=_auth(b)).status_code == 404
    assert client.get("/workouts/", headers=_auth(b)).json() == []
