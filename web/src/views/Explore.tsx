/* Explore: where to go and what to do, the first question a traveller has. Cities from the inventory as photographs
   that dissolve into brass pixels on hover, and ready-made trips as a flowing menu. Choosing either opens the
   Planner tab, already planning that request. */
import { useNavigate } from "react-router-dom";

import { IMG, useReducedMotion } from "../landing/parts";
import Aurora from "../vendor/reactbits/Aurora";
import BlurText from "../vendor/reactbits/BlurText";
import FlowingMenu from "../vendor/reactbits/FlowingMenu";
import PixelCard from "../vendor/reactbits/PixelCard";
import SplitText from "../vendor/reactbits/SplitText";
import "./views.css";

// every city here is in the synthetic inventory, flying from Delhi
const CITIES = [
  { code: "ROM", name: "Rome", country: "Italy", line: "History, museums and food", photo: "rome", nights: 5 },
  { code: "FLR", name: "Florence", country: "Italy", line: "Museums, food and cooking classes", photo: "florence", nights: 4 },
  { code: "PAR", name: "Paris", country: "France", line: "Museums, food and architecture", photo: "paris", nights: 5 },
  { code: "BCN", name: "Barcelona", country: "Spain", line: "Architecture, beaches and nightlife", photo: "barcelona", nights: 5 },
  { code: "AMS", name: "Amsterdam", country: "Netherlands", line: "Museums, canals and nightlife", photo: "amsterdam", nights: 4 },
  { code: "IST", name: "Istanbul", country: "Türkiye", line: "History, food and bazaars", photo: "istanbul", nights: 5 },
  { code: "DXB", name: "Dubai", country: "UAE", line: "Shopping, nightlife and the skyline", photo: "dubai", nights: 4 },
  { code: "KYO", name: "Kyoto", country: "Japan", line: "Temples, food and nature", photo: "kyoto", nights: 5 },
];

// ready-made trips: requests the planner answers from the inventory
const TRIPS = [
  { text: "Rome · Florence · Barcelona", meta: "10 nights · 2 adults · ₹4 lakh", photo: "florence",
    request: "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food" },
  { text: "Paris · Rome", meta: "6 nights · 2 adults · ₹3 lakh", photo: "paris", request: "Paris and Rome, 6 nights, 2 adults, ₹3 lakh" },
  { text: "Rome · Florence", meta: "8 nights · family of 4 · ₹5 lakh", photo: "rome", request: "Rome and Florence, 8 nights, 4 adults, ₹5 lakh" },
  { text: "Paris · Rome · Barcelona · Amsterdam", meta: "12 nights · 2 adults · ₹6 lakh", photo: "amsterdam",
    request: "Paris, Rome, Barcelona and Amsterdam, 12 nights, 2 adults, ₹6 lakh" },
  { text: "Vienna · Prague", meta: "5 nights · 2 adults · ₹2.5 lakh", photo: "", request: "Vienna and Prague, 5 nights, 2 adults, ₹2.5 lakh" },
];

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
          <p className="view-lead">Pick a city or a ready-made trip. The planner opens with it already planning: three valid trips,
            each checked against every booking rule.</p>
        </div>
      </header>

      <section className="view-sec">
        <div className="lp-wrap">
          <div className="lp-head"><BlurText text="Cities in the inventory" className="view-h2" animateBy="words" delay={80} /><p>Every flight from Delhi, every hotel and every activity below comes from the synthetic TBO inventory.</p></div>
          <ul className="ex-grid">
            {CITIES.map((c) => (
              <li key={c.code}>
                <PixelCard className="ex-pixel" colors={["#c6a15a", "#e3cc95", "#f3efe2", "#9c7633"]} gap={7} speed={38} radius={22} theme="dark" origin="pointer" noFocus>
                  <button type="button" className="ex-city" onClick={() => plan(`${c.name}, ${c.nights} nights, 2 adults, ₹2.5 lakh`)}>
                    <img src={IMG(c.photo)} alt="" width={600} height={760} loading="lazy" decoding="async" />
                    <span className="ex-city-body">
                      <small>{c.country}</small>
                      <b>{c.name}</b>
                      <span>{c.line}</span>
                      <i>Plan {c.nights} nights</i>
                    </span>
                  </button>
                </PixelCard>
              </li>))}
          </ul>
        </div>
      </section>

      <section className="view-sec ex-trips">
        <div className="lp-wrap">
          <div className="lp-head"><BlurText text="Ready-made trips" className="view-h2" animateBy="words" delay={80} /><p>Hover to see the plan; choose one to open it in the planner.</p></div>
        </div>
        <div className="ex-menu">
          <FlowingMenu ariaLabel="Ready-made trips" speed={14} textColor="#12241e" bgColor="transparent" marqueeBgColor="#12241e" marqueeTextColor="#f3efe2"
            borderColor="rgba(18, 36, 30, 0.16)" imageShape="rounded" showArrow align="left"
            items={TRIPS.map((t) => ({ text: t.text, meta: t.meta, marquee: t.meta, image: t.photo ? IMG(t.photo) : undefined }))}
            onItemClick={(_, i, e) => { e.preventDefault(); plan(TRIPS[i].request); }} />
        </div>
      </section>
    </div>
  );
}
