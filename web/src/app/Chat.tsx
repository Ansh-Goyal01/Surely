import { useState } from "react";

import { api, ApiError, inr, type Draft, type PlanOut, type Question } from "../api";

const EXAMPLES = [
  "4 cities in Europe, 10 nights, 2 adults, ₹4 lakh, love museums, flexible by 2 days",
  "Paris, Rome and Barcelona for 9 nights, 2 adults, budget ₹3.5 lakh, food and history",
];
// Cooking classes exist only in BCN, DPS, FLR and KYO in the synthetic inventory (docs/DECISIONS.md D-019).
const REFINE_EXAMPLE = "swap Vienna for Florence and add a cooking class";
const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

/** Conversation → TripSpec. The LLM only reads the words; the confirmation and every number come from code. */
export function Chat({ onPlanned }: { onPlanned: (plan: PlanOut, draft: Draft) => void }) {
  const [text, setText] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [busy, setBusy] = useState<"read" | "plan" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    const words = text.trim();
    if (!words) return;
    setBusy("read");
    setError(null);
    try {
      const next = draft ? await api.refine(draft, words) : await api.intake(words);
      setDraft(next);
      setText("");
      setQuestions([]);
      // The solver probes real relaxations to word each question (several seconds), so it must not hold up the
      // confirmation: the draft is shown at once and the question appears when the measurement is ready.
      if (next.ready) api.questions(next).then((r) => setQuestions(r.questions)).catch(() => undefined);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(null);
    }
  }

  async function plan() {
    if (!draft?.spec) return;
    setBusy("plan");
    setError(null);
    try {
      onPlanned(await api.plan(draft.spec), draft);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel chat" aria-label="Describe the trip">
      <header className="panel-head"><h2>Describe the trip</h2><span className="code">{draft ? `READ BY ${draft.source.toUpperCase()}` : "COMPILE"}</span></header>
      <form onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <label htmlFor="req" className="code">{draft ? "CHANGE SOMETHING" : "YOUR REQUEST"}</label>
        <textarea id="req" rows={3} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={draft ? REFINE_EXAMPLE : EXAMPLES[0]} />
        <div className="actions">
          <button type="submit" className="btn" disabled={busy !== null || !text.trim()}>{busy === "read" ? "Reading…" : draft ? "Update" : "Compile"}</button>
          {!draft && EXAMPLES.map((ex) => (
            <button key={ex} type="button" className="chip code" onClick={() => setText(ex)}>{ex.slice(0, 34)}…</button>))}
          {draft && <button type="button" className="chip code" onClick={() => setText(REFINE_EXAMPLE)}>Try: {REFINE_EXAMPLE}</button>}
        </div>
      </form>

      {draft && (
        <div className="confirm" aria-live="polite">
          <h3>Here&apos;s what I understood</h3>
          <ul>{draft.understood.map((u) => <li key={u}>{u}</li>)}</ul>
          {draft.assumptions.length > 0 && <>
            <h3>I assumed</h3><ul className="assume">{draft.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></>}
          {(draft.missing?.length ?? 0) > 0 && <>
            <h3>I still need</h3><ul>{draft.missing?.map((m) => <li key={m}>{m}</li>)}</ul></>}
          {(draft.errors?.length ?? 0) > 0 && <ul className="error" role="alert">{draft.errors?.map((m) => <li key={m}>{m}</li>)}</ul>}
          {questions.map((q) => (
            <p key={q.id} className="question">{q.text}{q.saving ? <span className="code"> (saves {inr(q.saving)})</span> : null}</p>))}
          <button type="button" className="btn" disabled={!draft.ready || busy !== null} onClick={plan}>
            {busy === "plan" ? "Solving…" : "Plan this trip"}
          </button>
          {!draft.ready && <p className="code note">Answer what I still need above, then plan.</p>}
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}
