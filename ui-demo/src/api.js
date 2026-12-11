// Thin client for the waitlist FastAPI backend. Paths are proxied to :8000 by
// Vite (see vite.config.js), so these are same-origin requests in the browser.

async function request(method, path, body) {
  const opts = { method, headers: { "content-type": "application/json" } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* no body */
  }
  return { ok: res.ok, httpStatus: res.status, data };
}

export const api = {
  state: () => request("GET", "/state"),
  register: (learnerId, hasPrereq) =>
    request("POST", "/learners", {
      learner_id: learnerId,
      completed_courses: hasPrereq ? ["MATH101"] : [],
    }),
  setPrereq: (learnerId, grant) =>
    request("PATCH", `/learners/${encodeURIComponent(learnerId)}`, {
      completed_courses: grant ? ["MATH101"] : [],
    }),
  enroll: (learnerId) => request("POST", "/enroll", { learner_id: learnerId }),
  drop: (learnerId) => request("POST", "/drop", { learner_id: learnerId }),
};
