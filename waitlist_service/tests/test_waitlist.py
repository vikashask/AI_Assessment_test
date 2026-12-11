"""Focused tests for the enroll / drop / FIFO-waitlist slice.

Covers every item required by acceptance criterion 6:
available capacity, full capacity, duplicate requests, FIFO promotion,
prerequisite failure, and invalid/repeated drops. Plus the skip-and-retain
behaviour for an ineligible learner reaching the front of the queue.
"""

from __future__ import annotations

import pytest

from app.store import DropStatus, EnrollStatus, WaitlistService

PREREQ = "MATH101"


def make_service(capacity: int = 2) -> WaitlistService:
    return WaitlistService("CS101", "Intro", capacity, prerequisite=PREREQ)


def register_eligible(service: WaitlistService, *learner_ids: str) -> None:
    for lid in learner_ids:
        service.register_learner(lid, completed_courses=[PREREQ])


# --------------------------------------------------------------------------- #
# Criterion 1: enrollment succeeds with capacity + satisfied prerequisite
# --------------------------------------------------------------------------- #
def test_enroll_succeeds_with_capacity_and_prerequisite():
    service = make_service(capacity=2)
    register_eligible(service, "alice")

    result = service.enroll("alice")

    assert result.status is EnrollStatus.ENROLLED
    assert service.state()["enrolled"] == ["alice"]
    assert service.state()["seats_available"] == 1


# --------------------------------------------------------------------------- #
# Criterion 4 (part): prerequisite failure -> not enrolled
# --------------------------------------------------------------------------- #
def test_ineligible_learner_is_not_enrolled():
    service = make_service(capacity=2)
    service.register_learner("bob", completed_courses=[])  # missing MATH101

    result = service.enroll("bob")

    assert result.status is EnrollStatus.INELIGIBLE
    assert service.state()["enrolled"] == []
    assert service.state()["waitlist"] == []


# --------------------------------------------------------------------------- #
# Criterion 2: full capacity -> eligible learner waitlisted, once
# --------------------------------------------------------------------------- #
def test_full_course_waitlists_eligible_learner():
    service = make_service(capacity=1)
    register_eligible(service, "alice", "bob")

    assert service.enroll("alice").status is EnrollStatus.ENROLLED
    assert service.enroll("bob").status is EnrollStatus.WAITLISTED
    assert service.state()["enrolled"] == ["alice"]
    assert service.state()["waitlist"] == ["bob"]


def test_duplicate_enroll_does_not_create_duplicate_records():
    service = make_service(capacity=1)
    register_eligible(service, "alice", "bob")

    service.enroll("alice")
    # Repeat while enrolled.
    assert service.enroll("alice").status is EnrollStatus.ALREADY_ENROLLED
    service.enroll("bob")
    # Repeat while waitlisted.
    assert service.enroll("bob").status is EnrollStatus.ALREADY_WAITLISTED

    state = service.state()
    assert state["enrolled"] == ["alice"]
    assert state["waitlist"] == ["bob"]  # no duplicates


# --------------------------------------------------------------------------- #
# Criterion 3: drop opens a seat and promotes the earliest eligible waiter
# --------------------------------------------------------------------------- #
def test_drop_promotes_earliest_waitlisted_learner_fifo():
    service = make_service(capacity=1)
    register_eligible(service, "alice", "bob", "carol")

    service.enroll("alice")          # enrolled
    service.enroll("bob")            # waitlist[0]
    service.enroll("carol")          # waitlist[1]

    result = service.drop("alice")

    assert result.status is DropStatus.DROPPED
    assert result.promoted_learner_id == "bob"       # FIFO: earliest first
    state = service.state()
    assert state["enrolled"] == ["bob"]
    assert state["waitlist"] == ["carol"]


# --------------------------------------------------------------------------- #
# Criterion 4: ineligible learner at the front is skipped and RETAINED
# --------------------------------------------------------------------------- #
def test_ineligible_at_front_is_skipped_and_retained():
    service = make_service(capacity=1)
    register_eligible(service, "alice", "bob", "carol")

    service.enroll("alice")          # enrolled
    service.enroll("bob")            # waitlist[0]
    service.enroll("carol")          # waitlist[1]

    # Revoke bob's prerequisite AFTER he joined the queue.
    service.update_completed_courses("bob", [])

    result = service.drop("alice")

    assert result.status is DropStatus.DROPPED
    assert result.promoted_learner_id == "carol"     # bob skipped
    assert result.skipped_ineligible == ["bob"]
    state = service.state()
    assert state["enrolled"] == ["carol"]
    assert state["waitlist"] == ["bob"]              # retained, still waiting


def test_skipped_learner_promoted_once_eligible_again():
    service = make_service(capacity=1)
    register_eligible(service, "alice", "carol")
    service.register_learner("bob", completed_courses=[])  # ineligible

    service.enroll("alice")
    # bob is ineligible so cannot even join; register him eligible to queue him.
    service.update_completed_courses("bob", [PREREQ])
    service.enroll("bob")            # waitlist[0]
    service.enroll("carol")          # waitlist[1]
    service.update_completed_courses("bob", [])  # revoke again

    service.drop("alice")            # carol promoted, bob retained
    assert service.state()["enrolled"] == ["carol"]

    # bob regains the prerequisite and a seat frees up.
    service.update_completed_courses("bob", [PREREQ])
    result = service.drop("carol")
    assert result.promoted_learner_id == "bob"
    assert service.state()["enrolled"] == ["bob"]


# --------------------------------------------------------------------------- #
# Criterion 5: invalid requests and duplicate drops are clear and safe
# --------------------------------------------------------------------------- #
def test_drop_learner_not_present_is_clear_and_safe():
    service = make_service(capacity=2)
    register_eligible(service, "alice")
    service.enroll("alice")

    before = service.state()
    result = service.drop("alice")           # first drop: succeeds
    assert result.status is DropStatus.DROPPED
    # Repeated drop of the same learner.
    repeat = service.drop("alice")
    assert repeat.status is DropStatus.NOT_PRESENT
    # State not corrupted: alice gone, no negative capacity, no phantom records.
    state = service.state()
    assert state["enrolled"] == []
    assert state["seats_available"] == 2
    assert before["capacity"] == state["capacity"]


def test_unknown_learner_requests_are_rejected():
    service = make_service(capacity=2)
    assert service.enroll("ghost").status is EnrollStatus.UNKNOWN_LEARNER
    assert service.drop("ghost").status is DropStatus.UNKNOWN_LEARNER


def test_drop_waitlisted_learner_removes_from_queue_without_promotion():
    service = make_service(capacity=1)
    register_eligible(service, "alice", "bob")
    service.enroll("alice")
    service.enroll("bob")            # waitlisted

    result = service.drop("bob")
    assert result.status is DropStatus.REMOVED_FROM_WAITLIST
    assert result.promoted_learner_id is None
    state = service.state()
    assert state["enrolled"] == ["alice"]
    assert state["waitlist"] == []


# --------------------------------------------------------------------------- #
# Invariant I1: capacity is never exceeded
# --------------------------------------------------------------------------- #
def test_capacity_never_exceeded():
    service = make_service(capacity=2)
    register_eligible(service, "a", "b", "c", "d")
    for lid in ["a", "b", "c", "d"]:
        service.enroll(lid)
    state = service.state()
    assert len(state["enrolled"]) == 2
    assert state["waitlist"] == ["c", "d"]


def test_zero_capacity_sends_everyone_to_waitlist():
    service = make_service(capacity=0)
    register_eligible(service, "alice")
    assert service.enroll("alice").status is EnrollStatus.WAITLISTED


def test_negative_capacity_rejected():
    with pytest.raises(ValueError):
        WaitlistService("CS101", "Intro", -1)
