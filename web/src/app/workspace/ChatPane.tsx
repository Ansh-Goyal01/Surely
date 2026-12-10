import { useEffect, useRef, useState } from "react";

import { CityPhoto, SourceChip, Spinner, inr } from "./Bits";
import type { ChatMessage, EditResult, Followup, Idea } from "./types";
import { agentLabel, answerFollowup, applyEdit, applyFix, cancelEdit, pickIdea, replanAll, send, useWorkspace } from "./useWorkspace";

const STARTERS = [
  { label: "10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian", send: "10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian" },
  { label: "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food", send: "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food" },
];

function IdeaCards({ ideas, names }: { ideas: Idea[]; names: Record<string, string> }) {
  const busy = useWorkspace().busy !== "idle";
  return (
    <ul className="ideas" aria-label="Trip ideas">
      {ideas.map((idea) => (
        <li key={idea.id} className="idea">
          <div className="idea-photos">{idea.cities.map((c) => <CityPhoto key={c} code={c} name={names[c] ?? c} />)}</div>
          <h4>{idea.names.join(" · ")}</h4>
          <p className="code idea-meta">{Object.values(idea.nights).join(" + ")} nights · from {inr(idea.price_from)}</p>
          <ul className="why">{idea.why.map((w) => <li key={w}>{w}</li>)}</ul>
          <button type="button" className="btn" disabled={busy} onClick={() => void pickIdea(idea)}>Plan this trip</button>
        </li>))}
    </ul>
  );
}

function Diff({ edit, active }: { edit: EditResult; active: boolean }) {
  const busy = useWorkspace().busy !== "idle";
  const groups = (["changed", "added", "removed"] as const).map((k) => [k, edit.lines.filter((l) => l.kind === k)] as const);
  return (
    <div className="diff" aria-label="Proposed change">
      <p className="diff-head"><b>{edit.kept}</b> kept · <b>{edit.changed}</b> changed · <b>{edit.added}</b> added · <b>{edit.removed}</b> removed</p>
      {groups.map(([k, ls]) => ls.length > 0 && (
        <ul key={k} className={`diff-list diff-${k}`}>{ls.map((l) => <li key={l.text}><span className="diff-kind">{k}</span> {l.text}</li>)}</ul>))}
      <p className="diff-total">
        {inr(edit.cost_before)} → <strong>{inr(edit.cost_after)}</strong>{" "}
        <span className="code">({edit.delta >= 0 ? "+" : "−"}{inr(Math.abs(edit.delta))})</span> · all {edit.checks_total} hard rules still pass
      </p>
      {active && (
        <div className="actions">
          <button type="button" className="btn" disabled={busy} onClick={() => void applyEdit()}>Apply this change</button>
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={cancelEdit}>Keep my trip as it is</button>
        </div>)}
    </div>
  );
}

function Bubble({ m, last }: { m: ChatMessage; last: boolean }) {
  const s = useWorkspace();
  if (m.role === "user") return <li className="msg msg-user"><p>{m.text}</p></li>;
  const live = m.kind === "progress";
  const running = live && s.busy === "plan" && last;
  return (
    <li className={`msg msg-surely ${live ? "msg-progress" : ""}`}>
      {live ? (
        <>
          <p className="msg-title">{running ? <Spinner label={m.text} /> : <><span aria-hidden="true">✓ </span>{m.text}</>}</p>
          <ul className="progress" aria-live="polite">{(m.progress ?? []).map((p) => <li key={p}>{p}</li>)}</ul>
        </>
      ) : <p>{m.text}</p>}
      {m.notes?.map((n) => <p key={n} className="note-line">{n}</p>)}
      {m.cards && m.cards.length > 0 && (
        <ul className="fact-cards">
          {m.cards.map((c, i) => (
            <li key={c.title + i} className="fact-card">
              <b>{c.title}</b>{c.text && <p>{c.text}</p>}<SourceChip source={c.source} />
            </li>))}
        </ul>)}
      {m.ideas && <IdeaCards ideas={m.ideas} names={s.names} />}
      {m.edit && <Diff edit={m.edit} active={last && s.pendingEdit !== null} />}
      {m.agent && !live && <p className="code agent-line">{agentLabel(m.agent)}</p>}
      {m.chips && m.chips.length > 0 && last && (
        <div className="quick" role="group" aria-label="Quick replies">
          {m.chips.map((c) => <button key={c.label} type="button" className="chip" disabled={s.busy !== "idle"}
            onClick={() => (c.patch ? void applyFix(c.patch) : c.send === "__replan__" ? void replanAll() : c.send ? void send(c.send) : undefined)}>{c.label}</button>)}
        </div>)}
    </li>
  );
}

function Followups({ items }: { items: Followup[] }) {
  const busy = useWorkspace().busy !== "idle";
  if (!items.length) return null;
  return (
    <div className="followups" aria-label="Questions that could change the trip">
      {items.map((f) => (
        <div key={f.id} className="followup">
          <p>{f.text}</p>
          <div className="quick">{f.chips.map((c) => (
            <button key={c.label} type="button" className="chip" disabled={busy} onClick={() => void answerFollowup(c.patch, c.label)}>{c.label}</button>))}
          </div>
        </div>))}
    </div>
  );
}

export function ChatPane() {
  const s = useWorkspace();
  const [text, setText] = useState("");
  const list = useRef<HTMLOListElement>(null);
  // keep the newest message in view without scrolling the whole page
  useEffect(() => { const el = list.current; if (el) el.scrollTop = el.scrollHeight; }, [s.messages, s.busy, s.followups.length]);

  const working = s.busy !== "idle";
  const canSend = text.trim().length > 0 && !working; // F8: disabled only when empty or a request is running
  const submit = () => { if (!canSend) return; const t = text; setText(""); void send(t); };
  const progressText = s.busy === "plan" ? "Planning…" : s.busy === "edit" ? "Working out the change…" : s.busy === "workspace" ? "Building the trip…" : "Thinking…";
  const lastId = s.messages[s.messages.length - 1]?.id;

  return (
    <section className="chat-pane" aria-label="Conversation with Surely">
      <header className="pane-head">
        <h2>Your travel desk</h2>
        <span className="code ai-pill" title={s.agent?.providers.map((p) => `${p.name} ${p.model}: ${p.state}${p.reason ? ` (${p.reason})` : ""}`).join("\n") ?? ""}>
          {s.agent?.live ? `AI · ${s.agent.providers.find((p) => p.state === "ready")?.name ?? "paused"}` : "Offline parser"}
        </span>
      </header>
      <ol className="messages" aria-live="polite" ref={list}>
        {s.messages.length === 0 && (
          <li className="msg msg-surely">
            <p>Hello. Tell me about your trip in your own words, or start from one of these. I plan it, prove it against 12 rules, and answer your travel questions from sourced notes.</p>
            <div className="quick">{STARTERS.map((c) => <button key={c.label} type="button" className="chip" onClick={() => setText(c.send)}>{c.label}</button>)}</div>
          </li>)}
        {s.messages.map((m) => <Bubble key={m.id} m={m} last={m.id === lastId} />)}
        <li><Followups items={s.followups} /></li>
      </ol>
      {s.error && <p role="alert" className="error">{s.error}</p>}
      <form className="composer" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <label htmlFor="msg" className="sr-only">Message to Surely</label>
        <textarea id="msg" rows={2} value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
          placeholder={s.brief ? "Change something or ask a question: “make day 4 lighter”" : "Describe your trip, e.g. 10 days in Europe in June, ₹4 lakh for two"} />
        <button type="submit" className="btn" disabled={!canSend} aria-busy={working}>
          {working ? <Spinner label={progressText} /> : "Send"}
        </button>
      </form>
    </section>
  );
}
