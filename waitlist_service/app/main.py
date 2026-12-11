"""FastAPI wrapper around :class:`WaitlistService`.

Thin transport layer: it validates request shape via Pydantic and maps domain
results to JSON. All business logic lives in ``store.py``.

Design choice: defined domain outcomes (unknown learner, duplicate, not present,
ineligible) are returned as HTTP 200 with a clear ``status`` field rather than
as HTTP errors. They are expected results of a well-formed request, not
transport failures. Only malformed requests (bad JSON / missing fields) produce
4xx, handled automatically by FastAPI/Pydantic.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .store import WaitlistService

# One offering, per the scope boundary. Seeded with a small capacity and a
# prerequisite so the behaviour is easy to exercise by hand.
service = WaitlistService(
    course_id="CS101-FALL",
    title="Introduction to Computer Science",
    capacity=2,
    prerequisite="MATH101",
)

app = FastAPI(title="Course Waitlist Service", version="1.0.0")


class LearnerIn(BaseModel):
    learner_id: str
    name: str = ""
    completed_courses: list[str] = []


class CompletedIn(BaseModel):
    completed_courses: list[str]


class ActionIn(BaseModel):
    learner_id: str


@app.post("/learners")
def register_learner(body: LearnerIn):
    service.register_learner(body.learner_id, body.name, body.completed_courses)
    return {"learner_id": body.learner_id, "registered": True}


@app.patch("/learners/{learner_id}")
def update_learner(learner_id: str, body: CompletedIn):
    learner = service.update_completed_courses(learner_id, body.completed_courses)
    if learner is None:
        raise HTTPException(status_code=404, detail="unknown learner")
    return {
        "learner_id": learner_id,
        "completed_courses": sorted(learner.completed_courses),
        "eligible": service.is_eligible(learner_id),
    }


@app.post("/enroll")
def enroll(body: ActionIn):
    result = service.enroll(body.learner_id)
    return {"learner_id": result.learner_id, "status": result.status.value}


@app.post("/drop")
def drop(body: ActionIn):
    result = service.drop(body.learner_id)
    return {
        "learner_id": result.learner_id,
        "status": result.status.value,
        "promoted_learner_id": result.promoted_learner_id,
        "skipped_ineligible": result.skipped_ineligible,
    }


@app.get("/state")
def state():
    return service.state()
