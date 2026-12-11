"""Focused concurrency test.

The store guards every mutation with a single lock, so concurrent enroll
requests must not overfill the course or create duplicate records. We fire many
enrollments at once against a small capacity and assert the invariants hold.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.store import EnrollStatus, WaitlistService

PREREQ = "MATH101"


def test_concurrent_enrollments_never_exceed_capacity():
    capacity = 5
    learner_count = 50
    service = WaitlistService("CS101", "Intro", capacity, prerequisite=PREREQ)
    ids = [f"learner-{i}" for i in range(learner_count)]
    for lid in ids:
        service.register_learner(lid, completed_courses=[PREREQ])

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(service.enroll, ids))

    enrolled = [r for r in results if r.status is EnrollStatus.ENROLLED]
    waitlisted = [r for r in results if r.status is EnrollStatus.WAITLISTED]

    state = service.state()
    # I1: capacity respected exactly.
    assert len(state["enrolled"]) == capacity
    assert len(enrolled) == capacity
    # Everyone else is queued, no one dropped or duplicated.
    assert len(waitlisted) == learner_count - capacity
    assert len(state["waitlist"]) == learner_count - capacity
    # I2: no learner appears twice or in both lists.
    both = state["enrolled"] + state["waitlist"]
    assert len(both) == len(set(both)) == learner_count


def test_concurrent_duplicate_enrolls_create_one_record():
    service = WaitlistService("CS101", "Intro", capacity=10, prerequisite=PREREQ)
    service.register_learner("alice", completed_courses=[PREREQ])

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _: service.enroll("alice"), range(32)))

    enrolled = [r for r in results if r.status is EnrollStatus.ENROLLED]
    assert len(enrolled) == 1  # exactly one request took the seat
    assert service.state()["enrolled"] == ["alice"]
