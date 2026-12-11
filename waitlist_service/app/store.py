"""In-memory domain logic for a single course offering's enroll / drop / waitlist slice.

This module is framework-independent: it holds no FastAPI code so it can be unit
tested directly. The FastAPI layer in ``main.py`` is a thin wrapper around it.

Invariants maintained by :class:`WaitlistService` (see docs/DESIGN.md):
    I1. len(enrolled) <= capacity, always.
    I2. A learner_id appears in at most one of {enrolled, waitlist}.
    I3. The waitlist preserves FIFO (enqueue) order.
    I4. Only learners that are eligible at enqueue time are enrolled or waitlisted.
    I5. Promotion never enrolls an ineligible learner (eligibility re-checked).

All mutating operations are guarded by a single lock so the store is safe to call
from FastAPI's thread pool / concurrent requests.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Optional


class EnrollStatus(str, Enum):
    """Outcome of an enroll request. Values are stable, client-facing strings."""

    ENROLLED = "enrolled"                    # took a seat
    WAITLISTED = "waitlisted"                # course full, joined the queue
    ALREADY_ENROLLED = "already_enrolled"    # idempotent: no duplicate created
    ALREADY_WAITLISTED = "already_waitlisted"  # idempotent: no duplicate created
    INELIGIBLE = "ineligible"                # prerequisite not satisfied
    UNKNOWN_LEARNER = "unknown_learner"      # learner_id not registered


class DropStatus(str, Enum):
    """Outcome of a drop request."""

    DROPPED = "dropped"                          # was enrolled; seat freed
    REMOVED_FROM_WAITLIST = "removed_from_waitlist"  # was waiting; left the queue
    NOT_PRESENT = "not_present"                  # not enrolled and not waitlisted
    UNKNOWN_LEARNER = "unknown_learner"          # learner_id not registered


@dataclass
class Learner:
    learner_id: str
    name: str = ""
    completed_courses: set[str] = field(default_factory=set)


@dataclass
class EnrollResult:
    status: EnrollStatus
    learner_id: str


@dataclass
class DropResult:
    status: DropStatus
    learner_id: str
    promoted_learner_id: Optional[str] = None
    # Learners skipped during promotion because they were ineligible at that
    # moment. They are RETAINED in the waitlist (skip-and-retain policy).
    skipped_ineligible: list[str] = field(default_factory=list)


class WaitlistService:
    """Enroll / drop / FIFO-waitlist logic for exactly one course offering.

    Eligibility policy (stated assumption): a learner is eligible iff the
    offering has no prerequisite, or the learner has completed the prerequisite
    course. Eligibility is checked at enroll time, at waitlist-join time, and
    re-checked at promotion time. If a learner at the front of the queue is
    ineligible at promotion time, they are SKIPPED but RETAINED in place, and
    the next eligible learner is promoted instead.
    """

    def __init__(
        self,
        course_id: str,
        title: str,
        capacity: int,
        prerequisite: Optional[str] = None,
    ) -> None:
        if capacity < 0:
            raise ValueError("capacity must be >= 0")
        self.course_id = course_id
        self.title = title
        self.capacity = capacity
        self.prerequisite = prerequisite  # required completed course code, or None

        self._learners: dict[str, Learner] = {}
        self._enrolled: list[str] = []   # enrollment order
        self._waitlist: list[str] = []   # FIFO; index 0 is the earliest waiter
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Learner registry
    # ------------------------------------------------------------------ #
    def register_learner(
        self,
        learner_id: str,
        name: str = "",
        completed_courses: Optional[Iterable[str]] = None,
    ) -> Learner:
        """Register (or overwrite) a learner. Registration does not enroll."""
        with self._lock:
            learner = Learner(learner_id, name, set(completed_courses or []))
            self._learners[learner_id] = learner
            return learner

    def update_completed_courses(
        self, learner_id: str, completed_courses: Iterable[str]
    ) -> Optional[Learner]:
        """Replace a learner's completed-course set. Returns None if unknown.

        This is what makes the "ineligible learner at the front of the queue"
        scenario reachable: an admin can revoke a prerequisite after the learner
        has already joined the waitlist.
        """
        with self._lock:
            learner = self._learners.get(learner_id)
            if learner is None:
                return None
            learner.completed_courses = set(completed_courses)
            return learner

    def is_eligible(self, learner_id: str) -> bool:
        learner = self._learners.get(learner_id)
        if learner is None:
            return False
        if self.prerequisite is None:
            return True
        return self.prerequisite in learner.completed_courses

    # ------------------------------------------------------------------ #
    # Core operations
    # ------------------------------------------------------------------ #
    def enroll(self, learner_id: str) -> EnrollResult:
        with self._lock:
            if learner_id not in self._learners:
                return EnrollResult(EnrollStatus.UNKNOWN_LEARNER, learner_id)
            # Idempotency: a repeat request never creates a duplicate record.
            if learner_id in self._enrolled:
                return EnrollResult(EnrollStatus.ALREADY_ENROLLED, learner_id)
            if learner_id in self._waitlist:
                return EnrollResult(EnrollStatus.ALREADY_WAITLISTED, learner_id)
            if not self._is_eligible_unlocked(learner_id):
                return EnrollResult(EnrollStatus.INELIGIBLE, learner_id)
            if len(self._enrolled) < self.capacity:
                self._enrolled.append(learner_id)
                return EnrollResult(EnrollStatus.ENROLLED, learner_id)
            self._waitlist.append(learner_id)
            return EnrollResult(EnrollStatus.WAITLISTED, learner_id)

    def drop(self, learner_id: str) -> DropResult:
        with self._lock:
            if learner_id not in self._learners:
                return DropResult(DropStatus.UNKNOWN_LEARNER, learner_id)
            if learner_id in self._enrolled:
                self._enrolled.remove(learner_id)
                promoted, skipped = self._promote_one_unlocked()
                return DropResult(
                    DropStatus.DROPPED, learner_id, promoted, skipped
                )
            if learner_id in self._waitlist:
                # Dropping a waiting learner simply cancels their queue entry.
                self._waitlist.remove(learner_id)
                return DropResult(DropStatus.REMOVED_FROM_WAITLIST, learner_id)
            # Repeated/invalid drop: clear result, no state change (I1, I2 hold).
            return DropResult(DropStatus.NOT_PRESENT, learner_id)

    # ------------------------------------------------------------------ #
    # Internal helpers (assume the lock is already held)
    # ------------------------------------------------------------------ #
    def _is_eligible_unlocked(self, learner_id: str) -> bool:
        learner = self._learners.get(learner_id)
        if learner is None:
            return False
        if self.prerequisite is None:
            return True
        return self.prerequisite in learner.completed_courses

    def _promote_one_unlocked(self) -> tuple[Optional[str], list[str]]:
        """Fill at most one freed seat with the earliest *eligible* waiter.

        Scans the waitlist front-to-back. Ineligible learners are skipped and
        left in place (skip-and-retain). Returns (promoted_id_or_None, skipped).
        """
        skipped: list[str] = []
        if len(self._enrolled) >= self.capacity:
            return None, skipped  # no seat actually available (defensive)
        for lid in self._waitlist:  # FIFO order
            if self._is_eligible_unlocked(lid):
                self._waitlist.remove(lid)
                self._enrolled.append(lid)
                return lid, skipped
            skipped.append(lid)
        return None, skipped

    # ------------------------------------------------------------------ #
    # Read-only view
    # ------------------------------------------------------------------ #
    def state(self) -> dict:
        with self._lock:
            return {
                "course_id": self.course_id,
                "title": self.title,
                "capacity": self.capacity,
                "prerequisite": self.prerequisite,
                "enrolled": list(self._enrolled),
                "waitlist": list(self._waitlist),
                "seats_available": self.capacity - len(self._enrolled),
            }
