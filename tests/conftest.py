import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def api():
    base_url = os.getenv("BASE_URL")
    if base_url:
        client = httpx.Client(base_url=base_url, timeout=10)
    else:
        from fastapi.testclient import TestClient
        from sut.app.main import app
        client = TestClient(app)
    yield client
    client.close()


@pytest.fixture(autouse=True)
def _reset_state(api):
    assert api.post("/reset").status_code == 204
    yield


def future(hours: float = 24) -> datetime:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).replace(second=0, microsecond=0)


@pytest.fixture
def make_user(api):
    def _make(name="Alice", email=None, role="user"):
        email = email or f"{name.lower()}@example.com"
        r = api.post("/users", json={"name": name, "email": email, "role": role})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def admin(make_user):
    return make_user("Admin", "admin@example.com", "admin")


@pytest.fixture
def make_room(api, admin):
    def _make(name="Salle A", capacity=10):
        r = api.post("/rooms", json={"name": name, "capacity": capacity},
                     headers={"X-User-Id": str(admin["id"])})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture
def book(api):
    def _book(user, room, start, hours=1, attendees=1):
        return api.post("/bookings", json={
            "room_id": room["id"],
            "start": start.isoformat(),
            "end": (start + timedelta(hours=hours)).isoformat(),
            "attendees": attendees,
        }, headers={"X-User-Id": str(user["id"])})
    return _book