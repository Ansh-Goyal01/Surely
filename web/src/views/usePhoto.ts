/* Photos for Explore. The original cities use the app's own files. The others show the lead photograph of a Wikipedia
   article about the city's best-known sight, through Wikipedia's public REST API (it allows browser requests from any
   site). Results are cached for the session; anything that fails resolves to null and the card shows its plain
   background instead. */
import { useEffect, useState } from "react";

import { IMG } from "../landing/parts";
import type { Place } from "./places";

const WIDTH = 960; // one of Wikimedia's standard thumbnail widths
const memo = new Map<string, Promise<WikiPhoto | null>>();

export type WikiPhoto = { src: string; page: string };

export function wikiPhoto(title: string): Promise<WikiPhoto | null> {
  let hit = memo.get(title);
  if (!hit) {
    hit = (async () => {
      try {
        const key = `wp:${title}`;
        const saved = sessionStorage.getItem(key);
        if (saved) return JSON.parse(saved) as WikiPhoto;
        const r = await fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title)}`);
        if (!r.ok) return null;
        const j = await r.json() as { thumbnail?: { source: string }; originalimage?: { source: string; width: number }; content_urls?: { desktop?: { page?: string } } };
        const thumb = j.thumbnail?.source, orig = j.originalimage;
        if (!thumb && !orig) return null;
        const src = orig && orig.width > WIDTH && thumb ? thumb.replace(/\/\d+px-/, `/${WIDTH}px-`) : (orig?.source ?? thumb!);
        const out = { src, page: j.content_urls?.desktop?.page ?? `https://en.wikipedia.org/wiki/${title}` };
        try { sessionStorage.setItem(key, JSON.stringify(out)); } catch { /* storage full or blocked: fine */ }
        return out;
      } catch {
        return null;
      }
    })();
    memo.set(title, hit);
  }
  return hit;
}

/** The photo for a place: its local file at once, or its Wikipedia photo once loaded (null until then or on failure). */
export function usePhoto(place: { photo?: string; wiki?: string } | undefined): string | null {
  const local = place?.photo ? IMG(place.photo) : null;
  const [remote, setRemote] = useState<string | null>(null);
  useEffect(() => {
    if (local || !place?.wiki) return;
    let live = true;
    void wikiPhoto(place.wiki).then((p) => { if (live) setRemote(p?.src ?? null); });
    return () => { live = false; };
  }, [local, place?.wiki]);
  return local ?? remote;
}

/** Photos for many places at once, keyed by code (for the trip menus). */
export function usePhotos(places: Place[]): Record<string, string> {
  const [out, setOut] = useState<Record<string, string>>(() =>
    Object.fromEntries(places.filter((p) => p.photo).map((p) => [p.code, IMG(p.photo!)])));
  const key = places.map((p) => p.code).join();
  useEffect(() => {
    let live = true;
    for (const p of places) {
      if (p.photo || !p.wiki) continue;
      void wikiPhoto(p.wiki).then((w) => { if (live && w) setOut((o) => ({ ...o, [p.code]: w.src })); });
    }
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return out;
}
