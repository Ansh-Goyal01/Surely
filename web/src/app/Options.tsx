import { useLayoutEffect, useRef } from "react";

import { inr, type Option } from "../api";
import { Flip, fullMotion, gsap } from "../motion/gsap";

const LABELS: Record<string, { title: string; tone: "outline" | "rose" | "solid" }> = {
  cheapest: { title: "Cheapest", tone: "outline" },
  best_experience: { title: "Best experience", tone: "rose" },
  most_flexible: { title: "Most flexible", tone: "solid" },
};

const nightsOf = (o: Option) => o.itinerary.stays.reduce(
  (n, s) => n + Math.round((Date.parse(s.check_out) - Date.parse(s.check_in)) / 86_400_000), 0);

const route = (o: Option, names: Record<string, string>) =>
  [...o.itinerary.stays].sort((a, b) => a.check_in.localeCompare(b.check_in)).map((s) => names[s.city] ?? s.city);

/**
 * D1 in /app: three small cards sit stacked in 3D, then unfold into three columns with GSAP Flip
 * (expo.inOut, 1.1 s), once per plan. Each column is one real solver output; every figure is read from it.
 */
export function Options({ options, names, selected, onSelect }: {
  options: Option[]; names: Record<string, string>; selected: string | null; onSelect: (o: Option) => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const planKey = options.map((o) => o.booking_id).join();

  useLayoutEffect(() => {
    const el = root.current;
    if (!el) return;
    if (!fullMotion()) return; // reduced motion / ?demo=safe: columns appear directly
    const cards = gsap.utils.toArray<HTMLElement>(".opt", el);
    el.classList.add("stacked");
    const state = Flip.getState(cards);
    el.classList.remove("stacked");
    const tween = Flip.from(state, { duration: 1.1, ease: "expo.inOut", absolute: true, onComplete: () => {
      gsap.fromTo(el.querySelectorAll(".opt li"), { opacity: 0, y: 8 }, { opacity: 1, y: 0, stagger: 0.04, duration: 0.3, ease: "power3.out" });
    } });
    return () => { tween.kill(); };
  }, [planKey]);

  return (
    <div ref={root} className="opts" role="list" aria-label={`${options.length} planned options`}>
      {options.map((o) => {
        const meta = LABELS[o.label] ?? { title: o.label, tone: "outline" as const };
        return (
          <button type="button" role="listitem" key={o.booking_id} data-flip-id={o.booking_id}
            className={`opt opt-${meta.tone} ${selected === o.booking_id ? "is-selected" : ""}`}
            aria-pressed={selected === o.booking_id} onClick={() => onSelect(o)}>
            <span className="code opt-id">{o.booking_id}</span>
            <h3>{meta.title}</h3>
            <p className="opt-total">{inr(o.total_cost)}</p>
            <ul>
              <li><span className="code">ROUTE</span>{route(o, names).join(" → ")}</li>
              <li><span className="code">NIGHTS</span>{nightsOf(o)}</li>
              <li><span className="code">FREE CANCELLATION</span>{o.free_cancellation_items} items</li>
              <li><span className="code">CONSTRAINTS</span>{o.checks_passed}/{o.checks_total} ✓</li>
            </ul>
            <span className="code opt-open">OPEN DEPARTURE BOARD →</span>
          </button>
        );
      })}
    </div>
  );
}
