import { useEffect, useState } from "react";

import { fetchChain, type ChainState, type ServiceState } from "./chain";

type View = { kind: "loading" } | { kind: "ready"; chain: ChainState };

const LABEL: Record<ServiceState, string> = { up: "UP", down: "DOWN", unknown: "UNKNOWN" };

function Row({ name, state }: { name: string; state: ServiceState }) {
  return (
    <li className="row">
      <span className="code">{name}</span>
      <span className={`code status status-${state}`}>{LABEL[state]}</span>
    </li>
  );
}

export function App() {
  const [view, setView] = useState<View>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setView({ kind: "loading" });
    fetchChain(controller.signal)
      .then((chain) => setView({ kind: "ready", chain }))
      .catch(() => undefined); // aborted by cleanup: a newer request owns the view
    return () => controller.abort();
  }, [attempt]);

  const chain = view.kind === "ready" ? view.chain : null;
  const hasFailure = chain !== null && (chain.gateway !== "up" || chain.solver !== "up");

  return (
    <main className="page">
      <p className="code eyebrow">Surely · PHASE 0 · SYNTHETIC DEV BUILD</p>
      <h1>Complex trips, compiled and kept alive.</h1>

      <section aria-live="polite" aria-label="Service chain">
        <ul className="rows">
          <Row name="WEB" state="up" />
          <Row name="GATEWAY" state={chain?.gateway ?? "unknown"} />
          <Row name="SOLVER" state={chain?.solver ?? "unknown"} />
        </ul>

        {view.kind === "loading" && <p className="code note">Checking the chain…</p>}
        {chain !== null && <p className="code note">{chain.detail}</p>}
        {hasFailure && (
          <button type="button" className="retry code" onClick={() => setAttempt((n) => n + 1)}>
            RETRY
          </button>
        )}
      </section>
    </main>
  );
}
