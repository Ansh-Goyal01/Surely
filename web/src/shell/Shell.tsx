/* The platform shell: one floating nav (React Bits GooeyNav in lacquer and brass) that stays put while the views
   swap underneath. A tab change draws a lacquer curtain across the screen, swaps the view behind it, and lifts it
   again: the old view fades out under the curtain, the new one fades in as it rises. No anchor scrolling anywhere. */
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Suspense, useEffect, useMemo, useRef } from "react";
import { Link, useLocation, useNavigate, useOutlet } from "react-router-dom";

import GooeyNav from "../vendor/reactbits/GooeyNav";
import "./shell.css";

export const TABS = [
  { label: "Story", href: "/", match: (p: string) => p === "/" || p === "/story" },
  { label: "Planner", href: "/planner", match: (p: string) => p.startsWith("/planner") },
  { label: "How it works", href: "/how-it-works", match: (p: string) => p.startsWith("/how-it-works") },
  { label: "Explore", href: "/explore", match: (p: string) => p.startsWith("/explore") },
  { label: "Live trips", href: "/watch", match: (p: string) => p.startsWith("/watch") },
  { label: "Traveller", href: "/traveller/T-0001", match: (p: string) => p.startsWith("/traveller") },
] as const;

export function Shell() {
  const location = useLocation();
  const navigate = useNavigate();
  const outlet = useOutlet();
  const reduce = useReducedMotion();
  const path = location.pathname;
  const active = Math.max(0, TABS.findIndex((t) => t.match(path)));
  // one key per tab, so moving inside a tab (a different traveller, say) does not draw the curtain
  const viewKey = TABS[active]?.href ?? path;
  const items = useMemo(() => TABS.map((t) => ({ label: t.label, href: t.href })), []);
  // the curtain is for moving between tabs, not for the first page load
  const first = useRef(true);
  useEffect(() => { first.current = false; }, []);

  useEffect(() => {
    document.documentElement.classList.add("in-shell");
    return () => document.documentElement.classList.remove("in-shell");
  }, []);

  return (
    <div className="shell-root" data-view={viewKey}>
      <header className="shell-bar">
        <Link to="/" className="shell-mark" aria-label="Surely, the story">Surely</Link>
        <div className="shell-nav">
          <GooeyNav items={items} activeIndex={active} onChange={(i) => navigate(TABS[i].href)}
            theme="dark" color="#c6a15a" activeTextColor="#12241e" colors={["#c6a15a", "#e3cc95", "#9c7633"]}
            size="md" particleCount={12} animationTime={560} gooeyness={0.55} />
        </div>
        <span className="shell-sim" title="Synthetic inventory, a mock of TBO's APIs and a simulated clock">Simulated</span>
      </header>

      {!reduce && !first.current && (
        <motion.div key={`curtain-${viewKey}`} className="shell-curtain" aria-hidden="true"
          initial={{ clipPath: "inset(100% 0% 0% 0%)" }}
          animate={{ clipPath: ["inset(100% 0% 0% 0%)", "inset(0% 0% 0% 0%)", "inset(0% 0% 0% 0%)", "inset(0% 0% 100% 0%)"] }}
          transition={{ duration: 1.05, times: [0, 0.36, 0.52, 1], ease: [0.76, 0, 0.24, 1] }}>
          <span className="shell-curtain-mark">{TABS[active]?.label}</span>
        </motion.div>
      )}

      <AnimatePresence mode="wait" initial={false} onExitComplete={() => window.scrollTo(0, 0)}>
        <motion.div key={viewKey} className="shell-view"
          initial={reduce ? false : { opacity: 0 }}
          animate={{ opacity: 1, transition: { duration: 0.45, delay: reduce ? 0 : 0.12 } }}
          exit={reduce ? { opacity: 1, transition: { duration: 0 } } : { opacity: 0, transition: { duration: 0.36, ease: "easeIn" } }}>
          <Suspense fallback={<div className="shell-wait" role="status"><span className="spinner" aria-hidden="true" />Opening…</div>}>{outlet}</Suspense>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

export default Shell;
