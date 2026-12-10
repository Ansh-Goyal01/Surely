/* Explore: where to go and what to do, the first question a traveller has. The ten most visited cities of 2025 first
   (a real ranking, with its source), then every other city the inventory covers, then ready-made trips. Choosing any
   of them opens the Planner tab, already planning that request. */
import { useNavigate } from "react-router-dom";

import { useReducedMotion } from "../landing/parts";
import Aurora from "../vendor/reactbits/Aurora";
import BlurText from "../vendor/reactbits/BlurText";
import FlowingMenu from "../vendor/reactbits/FlowingMenu";
import SplitText from "../vendor/reactbits/SplitText";
import { EUROPE_TRIPS, MORE_CITIES, MOST_VISITED_2025, PLACES, RANKING_SOURCE, WORLD_TRIPS, type Place, type Trip } from "./places";
import { usePhoto, usePhotos } from "./usePhoto";
import "./views.css";

function Photo({ src, alt }: { src: string | null; alt: string }) {
  return src ? <img src={src} alt={alt} width={600} height={760} loading="lazy" decoding="async" referrerPolicy="no-referrer"
    onError={(e) => { e.currentTarget.style.display = "none"; }} /> : null;
}

function CityCard({ place, onPlan, rank, visitors }: { place: Place; onPlan: (r: string) => void; rank?: number; visitors?: number }) {
  const src = usePhoto(place);
  return (
    <button type="button" className="ex-city" onClick={() => onPlan(place.request)} aria-label={`${place.name}, ${place.country}. ${place.cta}`}>
      <span className="ex-city-bg" aria-hidden="true"><span>{place.name}</span></span>
      <Photo src={src} alt="" />
      {rank !== undefined && <span className="ex-rank" aria-hidden="true">{rank}</span>}
      <span className="ex-city-body">
        <small>{visitors !== undefined ? `${visitors} million visitors in 2025` : place.country}</small>
        <b>{place.name}</b>
        <span>{place.line}</span>
        <i>{place.cta}</i>
      </span>
    </button>
  );
}

function RankedOnly({ name, rank, visitors, wiki }: { name: string; rank: number; visitors: number; wiki?: string }) {
  const src = usePhoto({ wiki });
  return (
    <div className="ex-city ex-city-off">
      <span className="ex-city-bg" aria-hidden="true"><span>{name}</span></span>
      <Photo src={src} alt="" />
      <span className="ex-rank" aria-hidden="true">{rank}</span>
      <span className="ex-city-body">
        <small>{visitors} million visitors in 2025</small>
        <b>{name}</b>
        <span>Umrah travel is not in this demo's inventory.</span>
      </span>
    </div>
  );
}

function TripMenu({ trips, label, onPlan }: { trips: Trip[]; label: string; onPlan: (r: string) => void }) {
  const photos = usePhotos(trips.map((t) => PLACES[t.code]));
  return (
    <div className="ex-menu" style={{ height: `${trips.length * 84}px` }}>
      <FlowingMenu ariaLabel={label} speed={14} textColor="#12241e" bgColor="transparent" marqueeBgColor="#12241e" marqueeTextColor="#f3efe2"
        borderColor="rgba(18, 36, 30, 0.16)" imageShape="rounded" showArrow align="left"
        items={trips.map((t) => ({ text: t.text, meta: t.meta, marquee: t.meta, image: photos[t.code] }))}
        onItemClick={(_, i, e) => { e.preventDefault(); onPlan(trips[i].request); }} />
    </div>
  );
}

export default function Explore() {
  const navigate = useNavigate();
  const reduce = useReducedMotion();
  const plan = (request: string) => navigate("/planner", { state: { request } });

  return (
    <div className="lp ex view">
      <header className="view-head view-head-dark ex-head">
        <div className="view-bg" aria-hidden="true">
          <Aurora colorStops={["#1f3a31", "#c6a15a", "#12241e"]} amplitude={0.9} blend={0.55} speed={0.6} paused={reduce} intro={!reduce} />
        </div>
        <div className="lp-wrap view-head-in">
          <SplitText text="Where next?" tag="h1" className="view-title" textAlign="left" splitType="chars" effect="rise" trigger="load" delay={40} duration={0.9} />
          <p className="view-lead">Pick a city or a ready-made trip. The planner opens with it already planning: valid trips, each
            checked against every booking rule. Flights leave from Delhi.</p>
        </div>
      </header>

      <section className="view-sec">
        <div className="lp-wrap">
          <div className="lp-head">
            <BlurText text="The most visited cities of 2025" className="view-h2" animateBy="words" delay={80} />
            <p>Ranked by international arrivals. Source: <a href={RANKING_SOURCE.url} target="_blank" rel="noreferrer">{RANKING_SOURCE.label}</a>.
              Nine of the ten are in Surely's inventory.</p>
          </div>
          <ol className="ex-grid ex-grid-5">
            {MOST_VISITED_2025.map((c) => (
              <li key={c.rank}>
                {c.code ? <CityCard place={PLACES[c.code]} onPlan={plan} rank={c.rank} visitors={c.millions} />
                  : <RankedOnly name={c.name} rank={c.rank} visitors={c.millions} wiki={c.wiki} />}
              </li>))}
          </ol>
        </div>
      </section>

      <section className="view-sec ex-more">
        <div className="lp-wrap">
          <div className="lp-head"><BlurText text="Every other city Surely can plan" className="view-h2" animateBy="words" delay={80} />
            <p>Flights, hotels and activities for all of them come from the synthetic TBO inventory.</p></div>
          {MORE_CITIES.map((g) => (
            <div key={g.region} className="ex-region">
              <h3>{g.region}</h3>
              <ul className="ex-grid">
                {g.codes.map((code) => <li key={code}><CityCard place={PLACES[code]} onPlan={plan} /></li>)}
              </ul>
            </div>))}
        </div>
      </section>

      <section className="view-sec ex-credits">
        <div className="lp-wrap">
          <p className="ex-credit">Photos of {Object.values(PLACES).filter((p) => p.wiki).map((p) => p.name).concat("Mecca").join(", ")} are
            the lead images of these Wikipedia articles, where each photo's author and licence are given:{" "}
            {[...Object.values(PLACES).filter((p) => p.wiki).map((p) => p.wiki!), "Masjid_al-Haram"].map((w, i, all) => (
              <span key={w}><a href={`https://en.wikipedia.org/wiki/${w}`} target="_blank" rel="noreferrer">{w.replace(/_/g, " ")}</a>{i < all.length - 1 ? ", " : "."}</span>))}
          </p>
        </div>
      </section>

      <section className="view-sec ex-trips">
        <div className="lp-wrap">
          <div className="lp-head"><BlurText text="Ready-made trips" className="view-h2" animateBy="words" delay={80} /><p>Hover to see the plan; choose one to open it in the planner.</p></div>
          <h3 className="ex-menu-title">Around the world</h3>
        </div>
        <TripMenu trips={WORLD_TRIPS} label="Ready-made trips around the world" onPlan={plan} />
        <div className="lp-wrap"><h3 className="ex-menu-title">Europe</h3></div>
        <TripMenu trips={EUROPE_TRIPS} label="Ready-made trips in Europe" onPlan={plan} />
      </section>
    </div>
  );
}
