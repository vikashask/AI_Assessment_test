import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";

const OK = new Set(["enrolled", "dropped", "registered", "granted"]);
const WAIT = new Set(["waitlisted", "removed_from_waitlist", "revoked"]);

function statusClass(status) {
  if (OK.has(status)) return "ok";
  if (WAIT.has(status)) return "wait";
  return "warn";
}

export default function App() {
  const [course, setCourse] = useState(null);
  const [log, setLog] = useState([]);
  const [regId, setRegId] = useState("");
  const [regPrereq, setRegPrereq] = useState(true);
  const [actId, setActId] = useState("");
  const [eligId, setEligId] = useState("");
  const [error, setError] = useState("");

  const addLog = useCallback((action, status, extra) => {
    setLog((prev) =>
      [
        { id: Date.now() + Math.random(), time: new Date().toLocaleTimeString(), action, status, extra },
        ...prev,
      ].slice(0, 50)
    );
  }, []);

  const refresh = useCallback(async () => {
    const { ok, data } = await api.state();
    if (!ok || !data) {
      setError("Cannot reach the API. Is the backend running on :8000?");
      return;
    }
    setError("");
    setCourse(data);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function onRegister() {
    const id = regId.trim();
    if (!id) return;
    const { ok } = await api.register(id, regPrereq);
    addLog(`register ${id}${regPrereq ? "" : " (no prereq)"}`, ok ? "registered" : "error");
    setRegId("");
    refresh();
  }

  async function doAction(kind, id) {
    const learner = (id ?? "").trim();
    if (!learner) return;
    const { ok, data } = await api[kind](learner);
    const extra = [];
    if (data?.promoted_learner_id) extra.push(`promoted: ${data.promoted_learner_id}`);
    if (data?.skipped_ineligible?.length) extra.push(`skipped: ${data.skipped_ineligible.join(", ")}`);
    addLog(`${kind} ${learner}`, ok ? data?.status : "error", extra.join(" · "));
    refresh();
  }

  async function onSetPrereq(grant) {
    const id = eligId.trim();
    if (!id) return;
    const { ok } = await api.setPrereq(id, grant);
    addLog(`${grant ? "grant" : "revoke"} prereq ${id}`, ok ? (grant ? "granted" : "revoked") : "unknown_learner");
    refresh();
  }

  async function seed() {
    for (const id of ["alice", "bob", "carol"]) await api.register(id, true);
    await api.register("dave", false); // ineligible
    addLog("seed 4 learners (dave has no prereq)", "registered");
    refresh();
  }

  return (
    <div className="page">
      <header>
        <h1>Course Waitlist — React Demo</h1>
        <p className="sub">
          React + Vite UI for the <code>waitlist_service</code> API. Not part of the graded submission.
        </p>
      </header>

      {error && <div className="banner">{error}</div>}

      <div className="toolbar">
        <button className="primary" onClick={seed}>Seed demo learners</button>
        <button onClick={refresh}>Refresh state</button>
      </div>

      {course && (
        <section className="panel wide">
          <h2>Course</h2>
          <div className="seats">
            <b>{course.title}</b> ({course.course_id}) · capacity <b>{course.capacity}</b> ·
            prerequisite <b>{course.prerequisite || "none"}</b> · seats available{" "}
            <b>{course.seats_available}</b>
          </div>
          <div className="grid">
            <div>
              <label>Enrolled</label>
              <LearnerList
                items={course.enrolled}
                tag="enrolled"
                tagClass="ok"
                onDrop={(id) => doAction("drop", id)}
                emptyText="no one enrolled"
              />
            </div>
            <div>
              <label>Waitlist (FIFO — top is next)</label>
              <LearnerList
                items={course.waitlist}
                tag="waiting"
                tagClass="wait"
                numbered
                onDrop={(id) => doAction("drop", id)}
                emptyText="empty"
              />
            </div>
          </div>
        </section>
      )}

      <div className="grid">
        <section className="panel">
          <h2>Register a learner</h2>
          <label>Learner ID</label>
          <input value={regId} onChange={(e) => setRegId(e.target.value)} placeholder="e.g. dave" />
          <label className="check">
            <input type="checkbox" checked={regPrereq} onChange={(e) => setRegPrereq(e.target.checked)} />
            has prerequisite (MATH101)
          </label>
          <div className="actions">
            <button className="primary" onClick={onRegister}>Register</button>
          </div>
        </section>

        <section className="panel">
          <h2>Enroll / Drop</h2>
          <label>Learner ID</label>
          <input value={actId} onChange={(e) => setActId(e.target.value)} placeholder="learner id" />
          <div className="actions">
            <button className="primary" onClick={() => doAction("enroll", actId)}>Enroll</button>
            <button onClick={() => doAction("drop", actId)}>Drop</button>
          </div>
          <label className="mt">Toggle a learner's prerequisite</label>
          <div className="row">
            <input value={eligId} onChange={(e) => setEligId(e.target.value)} placeholder="learner id" />
            <button onClick={() => onSetPrereq(true)}>Grant</button>
            <button onClick={() => onSetPrereq(false)}>Revoke</button>
          </div>
        </section>
      </div>

      <section className="panel wide">
        <h2>Activity log</h2>
        <div className="log">
          {log.length === 0 && <div className="empty">no activity yet</div>}
          {log.map((l) => (
            <div className="logline" key={l.id}>
              <span className="muted">{l.time}</span> · {l.action} →{" "}
              <span className={`s ${statusClass(l.status)}`}>{l.status}</span>
              {l.extra && <span className="promo"> · {l.extra}</span>}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function LearnerList({ items, tag, tagClass, numbered, onDrop, emptyText }) {
  if (!items || items.length === 0) return <div className="empty">{emptyText}</div>;
  return (
    <ul className="list">
      {items.map((id, i) => (
        <li key={id}>
          <span>
            {numbered && <span className="pos">{i + 1}.</span>} {id}{" "}
            <span className={`chip ${tagClass}`}>{tag}</span>
          </span>
          <button className="mini" onClick={() => onDrop(id)}>drop</button>
        </li>
      ))}
    </ul>
  );
}
