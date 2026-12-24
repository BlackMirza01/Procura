import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { api, clearToken, getToken, login, setToken } from "./api";

function statusBadge(status) {
  const cls =
    status === "waiting_human"
      ? "badge wait"
      : status === "done"
        ? "badge done"
        : status === "failed" || status === "budget_stop"
          ? "badge fail"
          : "badge";
  return <span className={cls}>{status}</span>;
}

function LoginPage({ onLogin }) {
  const [email, setEmail] = useState("buyer@procura.local");
  const [password, setPassword] = useState("password123");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await login(email, password);
      setToken(data.access_token);
      onLogin();
    } catch (err) {
      setError(err.message || "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="panel login-card" onSubmit={submit}>
        <div className="brand">
          Pro<span>cura</span>
        </div>
        <p className="muted">Sourcing cases with human checkpoints.</p>
        <div className="field">
          <label>Email</label>
          <input value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="field">
          <label>Password</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {error && <p className="error">{error}</p>}
        <button className="btn" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}

function Shell({ user, onLogout, children }) {
  return (
    <div className="app-shell">
      <header className="topbar">
        <Link to="/" className="brand">
          Pro<span>cura</span>
        </Link>
        <div className="row">
          <span className="muted">{user?.email}</span>
          <button className="btn secondary" type="button" onClick={onLogout}>
            Log out
          </button>
        </div>
      </header>
      {children}
    </div>
  );
}

function CasesPage() {
  const [cases, setCases] = useState([]);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function load() {
    try {
      setCases(await api.cases());
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <>
      <div className="row" style={{ justifyContent: "space-between", marginBottom: "1rem" }}>
        <div>
          <h1>Cases</h1>
          <p className="muted">Open a sourcing run or start a new intake.</p>
        </div>
        <button className="btn" type="button" onClick={() => navigate("/new")}>
          New case
        </button>
      </div>
      <div className="panel">
        {error && <p className="error">{error}</p>}
        <ul className="case-list">
          {cases.map((c) => (
            <li key={c.id}>
              <div>
                <Link to={`/cases/${c.id}`}>
                  <strong>{c.title}</strong>
                </Link>
                <div className="muted">
                  {c.material} · {c.qty_t} t · €{c.cost_eur.toFixed(4)} · {c.steps_used} steps
                </div>
              </div>
              {statusBadge(c.status)}
            </li>
          ))}
          {!cases.length && <li className="muted">No cases yet.</li>}
        </ul>
      </div>
    </>
  );
}

function NewCasePage() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    title: "New sourcing case",
    material: "LLDPE film grade",
    qty_t: 500,
    delivery_place: "Rotterdam",
    delivery_by: "2026-03-15",
    budget_eur: 700000,
    freight_eur_per_t: 45,
    duty_pct: 0,
  });
  const [files, setFiles] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function set(key, value) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await api.createCase({
        ...form,
        qty_t: Number(form.qty_t),
        budget_eur: Number(form.budget_eur),
        freight_eur_per_t: Number(form.freight_eur_per_t),
        duty_pct: Number(form.duty_pct),
      });
      for (const file of files) {
        await api.upload(created.id, file);
      }
      navigate(`/cases/${created.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel" style={{ maxWidth: 640 }}>
      <h1>Case intake</h1>
      <p className="muted">Material, volume, place, date, budget, and quote files.</p>
      <form onSubmit={submit}>
        {[
          ["title", "Title"],
          ["material", "Material"],
          ["qty_t", "Quantity (t)"],
          ["delivery_place", "Delivery place"],
          ["delivery_by", "Delivery by"],
          ["budget_eur", "Budget (EUR)"],
          ["freight_eur_per_t", "Freight assumption €/t"],
          ["duty_pct", "Duty %"],
        ].map(([key, label]) => (
          <div className="field" key={key}>
            <label>{label}</label>
            <input value={form[key]} onChange={(e) => set(key, e.target.value)} required />
          </div>
        ))}
        <div className="field">
          <label>Quote PDFs / text (up to 10)</label>
          <input
            type="file"
            multiple
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
          />
        </div>
        {error && <p className="error">{error}</p>}
        <div className="row">
          <button className="btn" disabled={busy}>
            {busy ? "Saving…" : "Create case"}
          </button>
          <button className="btn secondary" type="button" onClick={() => navigate("/")}>
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}

function ApprovalPanel({ approval, onDone }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!approval) return null;

  async function decide(action) {
    setBusy(true);
    setError("");
    try {
      const value =
        action === "edit" || action === "answer"
          ? approval.kind === "recommendation"
            ? { chosen: note || approval.payload?.recommendation?.chosen }
            : approval.kind === "email"
              ? { body: note || approval.payload?.email_draft?.body }
              : approval.kind === "question"
                ? { reply: note || "ok" }
                : { notes: note }
          : null;
      await api.decide(approval.id, { action, value });
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const title =
    approval.kind === "plan"
      ? "Approve research plan"
      : approval.kind === "recommendation"
        ? "Approve recommendation"
        : approval.kind === "email"
          ? "Approve outbound email"
          : "Agents need an answer";

  return (
    <div className="panel">
      <h2>{title}</h2>
      <pre
        style={{
          whiteSpace: "pre-wrap",
          background: "#eef3f5",
          padding: "0.75rem",
          borderRadius: 10,
          fontSize: "0.85rem",
          overflow: "auto",
          maxHeight: 240,
        }}
      >
        {JSON.stringify(approval.payload, null, 2)}
      </pre>
      <div className="field">
        <label>Edit / answer (optional)</label>
        <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button className="btn" disabled={busy} onClick={() => decide("approve")}>
          Approve
        </button>
        <button className="btn secondary" disabled={busy} onClick={() => decide("edit")}>
          Edit & continue
        </button>
        {approval.kind === "question" && (
          <button className="btn secondary" disabled={busy} onClick={() => decide("answer")}>
            Answer
          </button>
        )}
        <button className="btn danger" disabled={busy} onClick={() => decide("reject")}>
          Reject
        </button>
      </div>
    </div>
  );
}

function CasePage() {
  const { id } = useParams();
  const [caseData, setCaseData] = useState(null);
  const [events, setEvents] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function refresh() {
    const [c, ev, ap] = await Promise.all([
      api.case(id),
      api.events(id),
      api.approvals(id),
    ]);
    setCaseData(c);
    setEvents(ev);
    setApprovals(ap);
  }

  useEffect(() => {
    refresh().catch((err) => setError(err.message));
  }, [id]);

  async function run() {
    setBusy(true);
    setError("");
    try {
      await api.run(id);
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const open = approvals.find((a) => a.status === "open");
  const state = caseData?.state || {};
  const rec = state.recommendation;
  const analysis = state.analysis;
  const sources = state.sources || {};

  return (
    <>
      {!caseData ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: "1rem" }}>
            <div>
              <h1>{caseData.title}</h1>
              <p className="muted">
                {caseData.material} · {caseData.qty_t} t to {caseData.delivery_place} by{" "}
                {caseData.delivery_by}
              </p>
            </div>
            <div className="row">
              {statusBadge(caseData.status)}
              {caseData.status === "draft" && (
                <button className="btn" disabled={busy} onClick={run}>
                  Start run
                </button>
              )}
            </div>
          </div>

          {error && <p className="error">{error}</p>}

          <div className="grid-2">
            <div>
              <div className="panel">
                <h2>Run timeline</h2>
                <p className="muted">
                  Fake tokens {caseData.tokens_in}/{caseData.tokens_out} · €
                  {caseData.cost_eur.toFixed(4)} · {caseData.steps_used} steps
                </p>
                <ul className="timeline">
                  {events.map((ev) => (
                    <li key={ev.id}>
                      <strong>
                        {ev.node} · {ev.type}
                      </strong>
                      <div className="meta">step {ev.step}</div>
                    </li>
                  ))}
                  {!events.length && <li className="muted">No steps yet — start the run.</li>}
                </ul>
              </div>

              {open && <ApprovalPanel approval={open} onDone={refresh} />}
            </div>

            <div>
              <div className="panel report">
                <h2>Report</h2>
                {!rec && <p className="muted">Recommendation shows up after analysis.</p>}
                {rec && (
                  <>
                    <dl>
                      <dt>Chosen</dt>
                      <dd>{rec.chosen}</dd>
                      <dt>Ranking</dt>
                      <dd>{(rec.ranking || []).join(" → ")}</dd>
                      <dt>Rationale</dt>
                      <dd>{rec.rationale}</dd>
                      <dt>Risks</dt>
                      <dd>{(rec.risks || []).join("; ") || "—"}</dd>
                    </dl>
                  </>
                )}
                {analysis?.scores && (
                  <table className="score-table" style={{ marginTop: "1rem" }}>
                    <thead>
                      <tr>
                        <th>Supplier</th>
                        <th>Landed €/t</th>
                        <th>Score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analysis.scores.map((s) => (
                        <tr key={s.supplier_name}>
                          <td>{s.supplier_name}</td>
                          <td>{s.landed_cost_per_t}</td>
                          <td>{s.score}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {!!Object.keys(sources).length && (
                  <div className="sources" style={{ marginTop: "1rem" }}>
                    <h3>Sources</h3>
                    <ul>
                      {Object.values(sources).map((s) => (
                        <li key={s.id}>
                          {s.url ? (
                            <a href={s.url} target="_blank" rel="noreferrer">
                              {s.label || s.url}
                            </a>
                          ) : (
                            <span>
                              {s.label} (file {s.file_id} p.{s.page})
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {state.email_draft && (
                  <div style={{ marginTop: "1rem" }}>
                    <h3>Email draft</h3>
                    <p className="muted">
                      To {state.email_draft.to} ·{" "}
                      {state.email_draft.sent ? "sent to outbox" : "not sent yet"}
                    </p>
                    <pre
                      style={{
                        whiteSpace: "pre-wrap",
                        background: "#eef3f5",
                        padding: "0.75rem",
                        borderRadius: 10,
                        fontSize: "0.85rem",
                      }}
                    >
                      {state.email_draft.subject}
                      {"\n\n"}
                      {state.email_draft.body}
                    </pre>
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  async function bootstrap() {
    if (!getToken()) {
      setReady(true);
      return;
    }
    try {
      setUser(await api.me());
    } catch {
      clearToken();
      setUser(null);
    } finally {
      setReady(true);
    }
  }

  useEffect(() => {
    bootstrap();
  }, []);

  if (!ready) return null;

  if (!user) {
    return <LoginPage onLogin={bootstrap} />;
  }

  return (
    <Shell
      user={user}
      onLogout={() => {
        clearToken();
        setUser(null);
      }}
    >
      <Routes>
        <Route path="/" element={<CasesPage />} />
        <Route path="/new" element={<NewCasePage />} />
        <Route path="/cases/:id" element={<CasePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Shell>
  );
}
