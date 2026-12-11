# UI Demo (React + Vite) — NOT part of the submission

The assignment **forbids a frontend** (Scope Boundaries). This folder is a local
React app to exercise the real API and demo the behaviour. **Do not submit it.**
It does not modify the graded `waitlist_service` code — it calls the API over a
Vite dev proxy.

Stack: **React 18 + Vite**, package manager **pnpm**.

## Run (two terminals)

**Terminal 1 — the API backend:**
```bash
cd waitlist_service
python3 -m venv .venv && source .venv/bin/activate   # if not already done
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

**Terminal 2 — the React UI:**
```bash
cd ui-demo
pnpm install
pnpm dev
```

Open the URL Vite prints (default **http://localhost:5173**). Vite proxies
`/learners`, `/enroll`, `/drop`, `/state` to the backend on `:8000`, so the
browser makes same-origin requests (no CORS changes to the graded code).

## Build (optional)
```bash
pnpm build      # outputs dist/
pnpm preview    # serve the production build
```

## Demo script

1. **Seed demo learners** — alice, bob, carol (have MATH101) + dave (does not).
2. Enroll alice, bob → seated (capacity 2). Enroll carol → waitlisted.
3. Enroll dave → `ineligible`.
4. Register erin (with prereq), enroll her → waitlisted behind carol.
5. **Revoke** carol's prerequisite, then **Drop** alice → erin is promoted and
   carol is skipped-and-retained. Watch the activity log (`promoted` / `skipped`)
   and the waitlist.

## Files
- `src/api.js` — fetch client for the API.
- `src/App.jsx` — the UI (course state, enroll/drop, eligibility toggle, log).
- `vite.config.js` — dev server + API proxy.
