import type { ReactNode } from "react";

import type { Source } from "./types";
import { PLACES } from "../../views/places";
import { usePhoto } from "../../views/usePhoto";

const PHOTO: Record<string, string> = { PAR: "paris", ROM: "rome", FLR: "florence", BCN: "barcelona", AMS: "amsterdam", IST: "istanbul", DXB: "dubai", KYO: "kyoto" };

/** Indian digit grouping, e.g. ₹4,00,000. */
export const inr = (n: number) => (n < 0 ? "−" : "") + "₹" + Math.abs(Math.round(n)).toLocaleString("en-IN");
export const dayMonth = (iso: string) => new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
export const weekday = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { weekday: "short" });
export const clock = (iso: string) => iso.slice(11, 16);
export const monthLong = (iso: string) => new Date(iso.slice(0, 10) + "T00:00:00").toLocaleDateString("en-GB", { month: "long" });
export const weekdayLong = (iso: string) => new Date(iso.slice(0, 10) + "T00:00:00").toLocaleDateString("en-GB", { weekday: "long" });

/** A small link that says where a fact came from and when it was last checked. */
export function SourceChip({ source, label }: { source: Source | { name: string; url: string } | null | undefined; label?: string }) {
  if (!source || !source.name) return null;
  const checked = "checked" in source && source.checked ? ` · checked ${source.checked}` : "";
  const text = label ?? source.name;
  return source.url
    ? <a className="src-chip code" href={source.url} target="_blank" rel="noreferrer noopener" title={`${source.name}${checked}`}>↗ {text}{checked}</a>
    : <span className="src-chip code" title={source.name}>{text}{checked}</span>;
}

/** City photo from the local story photos; cities without one get a designed tile (no stock image is invented). */
export function CityPhoto({ code, name, className = "" }: { code: string; name: string; className?: string }) {
  const file = PHOTO[code];
  // cities without a team image use the same Wikipedia photo as their Explore card, once it loads
  const remote = usePhoto(file ? undefined : PLACES[code]);
  const src = file ? `/images/surely/${file}.jpg` : remote;
  return src
    ? <img className={`city-photo ${className}`} src={src} alt="" width={320} height={200} loading="lazy" decoding="async" referrerPolicy="no-referrer" />
    : <span className={`city-photo city-tile ${className}`} aria-hidden="true">{name}</span>;
}

export function Spinner({ label }: { label: string }): ReactNode {
  return <span className="spinner-wrap" role="status"><span className="spinner" aria-hidden="true" /><span>{label}</span></span>;
}

export function Empty({ title, children }: { title: string; children: ReactNode }) {
  return <div className="ws-empty"><h3>{title}</h3><div>{children}</div></div>;
}
