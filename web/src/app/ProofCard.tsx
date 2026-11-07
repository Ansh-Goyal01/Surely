import type { ProofCard } from "../api";

/** One row per check the independent checker ran, with its measured values. OCR-B, thin rules. */
export function ProofCardView({ proof, title = "PROOF CARD" }: { proof: ProofCard | null; title?: string }) {
  if (!proof) return <p className="code note">No proof card: this itinerary has not been checked.</p>;
  const passed = proof.checks.filter((c) => c.passed).length;
  return (
    <section className="proof" aria-label={`${title}: ${passed} of ${proof.checks.length} checks passed`}>
      <header className="proof-head code">
        <span>{title}</span>
        <span>
          {passed}/{proof.checks.length} ✓
        </span>
      </header>
      <ul className="proof-rows">
        {proof.checks.map((c) => (
          <li key={c.id} className={`proof-row code ${c.passed ? "pass" : "fail"}`}>
            <span className="proof-mark" aria-hidden="true">
              {c.passed ? "✓" : "✗"}
            </span>
            <span className="proof-id">{c.id}</span>
            <span className="proof-name">{c.name}</span>
            <span className="proof-detail">{c.detail}</span>
          </li>
        ))}
      </ul>
      <p className="code proof-foot">Checked by an independent checker that shares no constraint code with the solver. Synthetic inventory.</p>
    </section>
  );
}

/** A stamp that drops on with back.out (addendum R3 / T1). Plain text so screen readers read it. */
export function Stamp({ children, tone = "ink" }: { children: string; tone?: "ink" | "rose" }) {
  return <span className={`stamp code stamp-${tone}`}>{children}</span>;
}
