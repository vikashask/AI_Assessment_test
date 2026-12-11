# Course Waitlist Service

A bounded enroll / drop / FIFO-waitlist slice for **one** course offering, built
as an in-memory service (the brief's fallback, since no starter project was
supplied). No frontend, no database, no catalog — per the scope boundaries.

- Domain logic: [`app/store.py`](app/store.py) (framework-independent, lock-guarded)
- HTTP layer: [`app/main.py`](app/main.py) (FastAPI, thin wrapper)
- Tests: [`tests/`](tests/)

See the deliverables in [`../docs/`](../docs/):
`DESIGN.md`, `AI_USE_RECORD.md`, `LIMITATIONS.md`, `Course-Registration-Rubric-Score.md`.

## Setup

Requires Python 3.10+.

```bash
cd waitlist_service
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run the tests

```bash
python -m pytest -v
```

Expected: **18 passed**. The suite covers available capacity, full capacity,
duplicate requests, FIFO promotion, prerequisite failure, invalid/repeated
drops, skip-and-retain for an ineligible learner at the front of the queue, and
a concurrency test.

## Run the service (optional, for manual exploration)

```bash
uvicorn app.main:app --reload
```

Then, in another terminal:

```bash
# Register two learners who have the prerequisite (MATH101) and one who does not
curl -s -X POST localhost:8000/learners -H 'content-type: application/json' \
  -d '{"learner_id":"alice","completed_courses":["MATH101"]}'
curl -s -X POST localhost:8000/learners -H 'content-type: application/json' \
  -d '{"learner_id":"bob","completed_courses":["MATH101"]}'
curl -s -X POST localhost:8000/learners -H 'content-type: application/json' \
  -d '{"learner_id":"carol","completed_courses":["MATH101"]}'

# Capacity is 2. alice + bob enroll; carol is waitlisted.
curl -s -X POST localhost:8000/enroll -H 'content-type: application/json' -d '{"learner_id":"alice"}'
curl -s -X POST localhost:8000/enroll -H 'content-type: application/json' -d '{"learner_id":"bob"}'
curl -s -X POST localhost:8000/enroll -H 'content-type: application/json' -d '{"learner_id":"carol"}'

# Drop alice -> a seat opens -> carol (earliest eligible waiter) is promoted
curl -s -X POST localhost:8000/drop -H 'content-type: application/json' -d '{"learner_id":"alice"}'

curl -s localhost:8000/state
```

Interactive API docs are at `http://localhost:8000/docs` while the server runs.

## API summary

| Method | Path                 | Purpose                                            |
| ------ | -------------------- | -------------------------------------------------- |
| POST   | `/learners`          | Register a learner with their completed courses    |
| PATCH  | `/learners/{id}`     | Update a learner's completed courses (eligibility) |
| POST   | `/enroll`            | Enroll a learner, or waitlist if full              |
| POST   | `/drop`              | Drop an enrolled/waitlisted learner; auto-promote  |
| GET    | `/state`             | Current enrolled list, waitlist, seats available   |
