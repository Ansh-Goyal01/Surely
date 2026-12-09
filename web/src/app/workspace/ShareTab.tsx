import { useEffect, useState } from "react";

import { ApiError } from "../../api";
import { Empty, inr } from "./Bits";
import { selectedOption, useWorkspace } from "./useWorkspace";
import { saveFile, ws, type QuoteInput, type QuoteResult } from "./wsApi";

const blankQuote: QuoteInput = { agency_name: "Your agency name", agent_name: "", client_name: "Client", markup: { kind: "percent", value: 8 }, service_fee: 0, notes: "", valid_days: 7 };
const say = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Please try again.");

async function copy(text: string): Promise<boolean> {
  // writeText can wait forever in an unfocused tab: never let that hold the buttons disabled
  try { return await Promise.race([navigator.clipboard.writeText(text).then(() => true), new Promise<boolean>((r) => setTimeout(() => r(false), 800))]); } catch { return false; }
}

export function ShareTab() {
  const s = useWorkspace();
  const opt = selectedOption(s);
  const [note, setNote] = useState<string | null>(null);
  const [link, setLink] = useState<string | null>(null);
  const [wa, setWa] = useState<string | null>(null);
  const [q, setQ] = useState<QuoteInput>(blankQuote);
  const [quote, setQuote] = useState<QuoteResult | null>(null);
  const [quoteToken, setQuoteToken] = useState<string | null>(null);
  const [approved, setApproved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // the client may open the (simulated) approval link in another tab: watch for it
  useEffect(() => {
    if (!quoteToken) return;
    const t = setInterval(() => { ws.shared(quoteToken).then((r) => setApproved(r.approved ? r.approved_at ?? "approved" : null)).catch(() => undefined); }, 3000);
    return () => clearInterval(t);
  }, [quoteToken]);

  if (!opt || !s.brief) return <Empty title="Open a trip to share it">A traveller page, a PDF, a calendar file and a WhatsApp message are built from the trip you open.</Empty>;
  const base = { brief: s.brief, itinerary: opt.itinerary, today: s.today };
  const run = async (fn: () => Promise<void>) => { setBusy(true); setNote(null); try { await fn(); } catch (e) { setNote(say(e)); } finally { setBusy(false); } };

  const makeLink = () => run(async () => {
    const { token } = await ws.share({ kind: "trip", ...base });
    const url = `${location.origin}/trip/${token}`;
    setLink(url);
    setNote((await copy(url)) ? "Link copied. It works on this machine while the gateway runs." : "Link ready below.");
  });
  const makeWa = () => run(async () => setWa((await ws.whatsapp(s.brief!, opt.itinerary, s.today)).text));
  const makeQuote = () => run(async () => { setQuote(await ws.quote(s.brief!, opt.itinerary, s.today, q)); setQuoteToken(null); setApproved(null); });
  const clientLink = () => run(async () => {
    if (!quote) return;
    const { token } = await ws.share({ kind: "quote", quote: quote.client_view, brief: s.brief, itinerary: opt.itinerary, today: s.today }, quote.client_view.quote_no);
    setQuoteToken(token);
    setNote((await copy(`${location.origin}/quote/${token}`)) ? "Client approval link copied (simulated)." : "Client link ready below.");
  });
  const num = (v: string) => Number(v) || 0;

  return (
    <div className="share-tab">
      <header className="pane-head"><h2>Share</h2><span className="code">Local · simulated · nothing is sent anywhere</span></header>
      <section aria-label="Traveller page and files" className="share-grid">
        <div className="share-card"><h3>Traveller page</h3><p>A read-only page with the day-by-day plan. It never shows agent details.</p>
          <button type="button" className="btn" disabled={busy} onClick={makeLink}>Create link</button>
          {link && <p className="code share-link"><a href={link} target="_blank" rel="noreferrer">{link}</a></p>}</div>
        <div className="share-card"><h3>Itinerary PDF</h3><p>A clean day-by-day document in the Surely style.</p>
          <button type="button" className="btn" disabled={busy} onClick={() => run(() => saveFile("/api/ws/doc/itinerary", base, "surely-itinerary.pdf"))}>Download PDF</button></div>
        <div className="share-card"><h3>Calendar file</h3><p>Every flight, transfer, check-in and activity as an .ics file (times in UTC, so any calendar shows the right moment).</p>
          <button type="button" className="btn" disabled={busy} onClick={() => run(() => saveFile("/api/ws/share/ics", base, "surely-trip.ics"))}>Download .ics</button></div>
        <div className="share-card"><h3>WhatsApp message</h3><p>Plain text you can paste into a chat.</p>
          <button type="button" className="btn" disabled={busy} onClick={makeWa}>Prepare message</button>
          {wa && <><textarea readOnly rows={8} value={wa} aria-label="WhatsApp message" />
            <button type="button" className="btn btn-ghost" onClick={async () => setNote((await copy(wa)) ? "Message copied." : "Select the text and copy it.")}>Copy</button></>}</div>
      </section>
      {note && <p role="status" className="note-box">{note}</p>}

      <section aria-label="Agent tools" className="agent-tools">
        <header className="pane-head"><h2>Agent tools</h2><span className="code">{s.mode === "agent" ? "Agent mode" : "Switch to agent mode to use these"}</span></header>
        {s.mode !== "agent" ? <p>Agent mode adds markup, a service fee, a branded quote PDF and a client approval link. Commission stays visible only to you.</p> : (
          <>
            <div className="editor-grid">
              <label>Agency name<input value={q.agency_name} onChange={(e) => setQ({ ...q, agency_name: e.target.value })} /></label>
              <label>Your name<input value={q.agent_name} onChange={(e) => setQ({ ...q, agent_name: e.target.value })} /></label>
              <label>Client name<input value={q.client_name} onChange={(e) => setQ({ ...q, client_name: e.target.value })} /></label>
              <label>Markup type<select value={q.markup.kind} onChange={(e) => setQ({ ...q, markup: { ...q.markup, kind: e.target.value as "percent" | "fixed" } })}>
                <option value="percent">Percent</option><option value="fixed">Fixed amount</option></select></label>
              <label>{q.markup.kind === "percent" ? "Markup (%)" : "Markup (₹)"}<input type="number" min={0} value={q.markup.value} onChange={(e) => setQ({ ...q, markup: { ...q.markup, value: num(e.target.value) } })} /></label>
              <label>Service fee (₹)<input type="number" min={0} value={q.service_fee} onChange={(e) => setQ({ ...q, service_fee: num(e.target.value) })} /></label>
              <label>Valid for (days)<input type="number" min={1} max={30} value={q.valid_days} onChange={(e) => setQ({ ...q, valid_days: num(e.target.value) || 7 })} /></label>
            </div>
            <label className="notes-label">Client notes (shown on the quote)<textarea rows={2} value={q.notes} onChange={(e) => setQ({ ...q, notes: e.target.value })} /></label>
            <button type="button" className="btn" disabled={busy} onClick={makeQuote}>Build quote</button>
            {quote && (
              <div className="quote-views">
                <div className="quote-agent" aria-label="Agent view: only you see this">
                  <h3>Agent view <span className="code">Only you see this</span></h3>
                  <dl>
                    <dt>Net cost</dt><dd>{inr(quote.agent_view.net_cost)}</dd>
                    <dt>Markup</dt><dd>{inr(quote.agent_view.markup_amount)}</dd>
                    <dt>Service fee</dt><dd>{inr(quote.agent_view.service_fee)}</dd>
                    <dt>Commission</dt><dd><b>{inr(quote.agent_view.commission)}</b> ({quote.agent_view.margin_pct}% of the client price)</dd>
                    <dt>Client pays</dt><dd>{inr(quote.agent_view.client_total)}</dd>
                  </dl>
                </div>
                <div className="quote-client" aria-label="Client view">
                  <h3>Client view <span className="code">What the client sees</span></h3>
                  <p className="code">{quote.client_view.quote_no} · valid until {quote.client_view.valid_until}</p>
                  <ul>{quote.client_view.lines.map((l) => <li key={l.group}>{l.label}: {inr(l.amount)}</li>)}</ul>
                  <p><b>Total {inr(quote.client_view.total)}</b> · {inr(quote.client_view.per_person)} per person</p>
                  <div className="actions">
                    <button type="button" className="btn" disabled={busy} onClick={() => run(() => saveFile("/api/ws/doc/quote", { ...base, quote: q }, `${quote.client_view.quote_no}.pdf`))}>Download branded quote (PDF)</button>
                    <button type="button" className="btn btn-ghost" disabled={busy} onClick={clientLink}>Create client approval link</button>
                  </div>
                  {quoteToken && <p className="code share-link"><a href={`/quote/${quoteToken}`} target="_blank" rel="noreferrer">{location.origin}/quote/{quoteToken}</a></p>}
                  {quoteToken && <p role="status" className="code">{approved ? `CLIENT APPROVED (SIMULATED) · ${approved}` : "Waiting for the client to approve (simulated)"}</p>}
                </div>
              </div>)}
          </>)}
      </section>
    </div>
  );
}
