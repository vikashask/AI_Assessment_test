"""A couple of smoke tests through the FastAPI layer.

These confirm the HTTP wrapper maps domain results to JSON correctly. The bulk
of behaviour is covered by the framework-independent tests in test_waitlist.py.
"""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    # Reload the module so each test gets a fresh in-memory service instance.
    import app.main as main

    importlib.reload(main)
    return TestClient(main.app)


def test_enroll_drop_promote_over_http(client):
    for lid in ["alice", "bob"]:
        client.post("/learners", json={"learner_id": lid, "completed_courses": ["MATH101"]})

    # Capacity is 2 by default; add a third to force a waitlist.
    client.post("/learners", json={"learner_id": "carol", "completed_courses": ["MATH101"]})

    assert client.post("/enroll", json={"learner_id": "alice"}).json()["status"] == "enrolled"
    assert client.post("/enroll", json={"learner_id": "bob"}).json()["status"] == "enrolled"
    assert client.post("/enroll", json={"learner_id": "carol"}).json()["status"] == "waitlisted"

    drop = client.post("/drop", json={"learner_id": "alice"}).json()
    assert drop["status"] == "dropped"
    assert drop["promoted_learner_id"] == "carol"

    state = client.get("/state").json()
    assert set(state["enrolled"]) == {"bob", "carol"}
    assert state["waitlist"] == []


def test_unknown_learner_over_http(client):
    resp = client.post("/enroll", json={"learner_id": "ghost"}).json()
    assert resp["status"] == "unknown_learner"


def test_malformed_request_is_422(client):
    # Missing required field -> FastAPI/Pydantic validation error.
    resp = client.post("/enroll", json={})
    assert resp.status_code == 422
