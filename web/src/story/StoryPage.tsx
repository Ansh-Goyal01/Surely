import "@fontsource-variable/newsreader/opsz.css";
import "@fontsource-variable/newsreader/opsz-italic.css";
import "./story.css";

import { Fragment, useLayoutEffect, useRef } from "react";
import { Link } from "react-router-dom";

import { CITE, IMG } from "./content";
import { initStory } from "./story";
import ShinyText from "../vendor/reactbits/ShinyText";

// Markup ported word for word from handoff/surely-story/story.html (the approved design).
// The page script (story.ts) runs once after mount; React never re-renders this tree.
const TITLE = "Surely: every trip, provably possible";
const LEDE = "A chatbot can describe ten nights across four European cities in seconds. It can't tell you the connection is shorter than the airport allows, the museum is closed on the day it booked, or the total is over budget. Surely checks all of that before you see a single option.";

const Lock = () => (
  <svg className="lock" viewBox="0 0 12 12" aria-hidden="true"><rect x="1.5" y="5" width="9" height="6.5" rx="1.5" fill="currentColor" /><path d="M3.5 5V3.6a2.5 2.5 0 015 0V5" fill="none" stroke="currentColor" strokeWidth="1.4" /></svg>
);

export default function StoryPage() {
  const ref = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const previous = document.title;
    document.title = TITLE;
    const stop = initStory(ref.current!);
    return () => { stop(); document.title = previous; };
  }, []);

  return (
    <div className="story" ref={ref}>
      <a className="sr" href="#story">Skip to the story</a>
      <div className="grain" aria-hidden="true"></div>
      <div className="cloudshade" aria-hidden="true"><i></i><i></i></div>

      <nav className="nav" aria-label="Main">
        <a className="brand" href="#top">SURELY<span className="sr-only">, back to top</span></a>
        <ul>
          <li><a href="#story">Story</a></li>
          <li><a href="#steps">How it works</a></li>
          <li><a href="#evidence">Evidence</a></li>
          <li><a href="#after">After the booking</a></li>
        </ul>
        <Link className="btn btn-solid" to="/planner" data-copilot="">Open the planner</Link>
      </nav>

      <main>
        {/* ============ HERO ============ */}
        <section className="hero" id="top" aria-label="Introduction">
          <canvas className="sky" id="sky-hero" aria-hidden="true"></canvas>
          <img className="sky-img" data-img="skyGolden" src={IMG.skyGolden} alt="" />
          <div className="window" aria-hidden="true"><div className="shade"><i></i></div></div>
          <div className="wall-shade" aria-hidden="true"></div>
          <div className="counter" aria-hidden="true"><span id="count">00</span><small>Checking twelve rules before take-off</small></div>
          <div className="hero-copy">
            <h1 className="d"><span className="ln"><span>Complex trips,</span></span><span className="ln"><span>compiled and</span></span><span className="ln"><span>kept alive.</span></span></h1>
            <p className="hc-fade">Surely plans multi-city trips that pass every booking rule before you see them, and repairs them when a city closes mid-journey.</p>
            <div className="hero-ctas hc-fade">
              <Link className="btn btn-solid" to="/planner" data-copilot=""><span className="dot"></span>Open the planner</Link>
            <Link className="btn btn-ghost after-link" to="/watch">Open the control tower</Link>
              <Link className="btn btn-ghost" to="/how-it-works">See how it works</Link>
            </div>
          </div>
          <div className="clocks hc-fade" aria-label="Local times">
            <div><span>New Delhi</span><b data-tz="Asia/Kolkata">--:--</b></div>
            <div><span>Rome</span><b data-tz="Europe/Rome">--:--</b></div>
            <div><span>Kyoto</span><b data-tz="Asia/Tokyo">--:--</b></div>
          </div>
          <div className="scrollhint hc-fade" aria-hidden="true"><i></i>Scroll to fly</div>
          <div className="hero-final" aria-hidden="true"><h2 className="d"><span className="ln"><span>Every trip,</span></span><span className="ln"><span>provably possible.</span></span></h2></div>
        </section>

        <div className="sheet">
          {/* ============ STATEMENT ============ */}
          <section className="statement" id="story">
            <p className="lede" data-words="">
              {LEDE.split(" ").map((w, i) => <Fragment key={i}>{i ? " " : ""}<span className="w">{w}</span></Fragment>)}
            </p>
            <h2 className="d proof-h" data-stretch="">Chatbots guess trips.<br />Surely proves them.</h2>
            <div className="proof">
              <div>
                <div className="rules">
                  <p>Surely's checker enforces twelve rules an itinerary must satisfy (H1 to H12) and refuses any plan that breaks one, for example:</p>
                  <div className="rule"><code>H2</code><span>A connection shorter than the airport's minimum connection time</span><em className="stamp">Refused</em></div>
                  <div className="rule"><code>H5</code><span>A total price above the stated budget</span><em className="stamp">Refused</em></div>
                  <div className="rule"><code>H4</code><span>An activity booked on a day the venue is closed</span><em className="stamp">Refused</em></div>
                </div>
              </div>
              <figure><img loading="lazy" decoding="async" data-img="florence" data-par="" src={IMG.florence} alt="Florence at sunset from above: the cathedral dome, bell tower and Palazzo Vecchio over terracotta rooftops" /><figcaption>Florence, a stop on a 4-city request</figcaption></figure>
            </div>
            <div className="stats" id="stats">
              <div className="stat"><b data-count="0.6" data-dec="1">0.6%</b><p>GPT-4 alone, plans meeting every constraint, TravelPlanner benchmark.<span className="who">Published, not ours: <a href={CITE.travelPlanner} target="_blank" rel="noopener noreferrer">Xie et al., ICML 2024</a></span></p></div>
              <div className="stat"><b data-count="44.4" data-dec="1">44.4%</b><p>ATLAS, a multi-agent LLM system, on the TravelPlanner validation set (35.0% on its test set).<span className="who">Published, not ours: <a href={CITE.atlas} target="_blank" rel="noopener noreferrer">Choi et al., ICLR 2026</a></span></p></div>
              <div className="stat ours"><b><span className="u" data-count="98" data-dec="0">98%</span></b><p>Surely on 50 hard synthetic requests: a valid plan or a proof that none exists. The LLM-only baseline has not been run in full (6 of 50 requests before a free-tier limit), so no like-for-like claim is made.<span className="who">Measured by us on simulated inventory: eval/reports/breaking_test.json</span></p></div>
            </div>
            <p className="cite">Solver-backed planners report far higher TravelPlanner scores: 97.9% on its 1,000-task test set (<a href={CITE.openSymbolic} target="_blank" rel="noopener noreferrer">OpenSymbolicAI, self-reported</a>) and 97.0% for GPT-4 with an SMT solver plus a JSON pre-step, 93.9% headline (<a href={CITE.hao} target="_blank" rel="noopener noreferrer">Hao et al.</a>). Published, not ours; TravelPlanner is a different benchmark from our synthetic one.</p>
          </section>

          {/* ============ CITY WALL ============ */}
          <section className="cities" aria-label="Destinations">
            <p className="cities-note">Complex, multi-city trips are where advisors win, <em>and where chatbots break.</em></p>
            <div className="wall" aria-hidden="true">
              <div className="wall-row" data-dir="-1"><span data-img="rome">Rome</span><span data-img="paris">Paris</span><span data-img="kyoto">Kyoto</span><span>Prague</span><span data-img="dubai">Dubai</span><span data-img="rome">Rome</span><span data-img="paris">Paris</span><span data-img="kyoto">Kyoto</span><span>Prague</span></div>
              <div className="wall-row o" data-dir="1"><span>Vienna</span><span data-img="istanbul">Istanbul</span><span data-img="amsterdam">Amsterdam</span><span>Bali</span><span>Lisbon</span><span>Vienna</span><span data-img="istanbul">Istanbul</span><span data-img="amsterdam">Amsterdam</span><span>Bali</span></div>
              <div className="wall-row" data-dir="-1"><span data-img="barcelona">Barcelona</span><span data-img="florence">Florence</span><span>Singapore</span><span data-img="dubai">Dubai</span><span data-img="barcelona">Barcelona</span><span data-img="florence">Florence</span><span>Singapore</span></div>
              <div className="wall-row o" data-dir="1"><span data-img="kyoto">Kyoto</span><span>Zurich</span><span data-img="paris">Paris</span><span>Seoul</span><span data-img="rome">Rome</span><span data-img="kyoto">Kyoto</span><span>Zurich</span><span data-img="paris">Paris</span><span>Seoul</span></div>
            </div>
            <figure className="peek" aria-hidden="true"><img alt="" /><figcaption></figcaption></figure>
          </section>

          {/* ============ STEPS ============ */}
          <section className="steps" id="steps" aria-label="How Surely works">
            <div className="steps-track">
              <svg className="thread" aria-hidden="true"><path className="base" /><path className="live" /><g className="plane"><path d="M14 0 L-8 -8 L-4 0 L-8 8 Z" /></g></svg>
              <div className="panel steps-intro">
                <h2 className="d">Five steps.<br />One thread.</h2>
                <p>Follow one request from a sentence typed by an advisor to a trip that survives a city closing halfway through it.</p>
              </div>

              <article className="panel step">
                <span className="station">01</span>
                <figure><img loading="lazy" decoding="async" data-img="rome" src={IMG.rome} alt="The Colosseum at dawn, seen from an empty road lined with umbrella pines" /><span className="tag">Rome, first city on the request</span></figure>
                <div className="step-copy">
                  <h3>Compile</h3>
                  <p>A request in plain words becomes a typed TripSpec you confirm.</p>
                  <div className="ui">
                    <div className="bubble">4 cities in Europe, 10 nights, 2 adults, ₹4 lakh, love museums, flexible by 2 days</div>
                    <dl className="spec"><dt>Cities</dt><dd>4, Europe</dd><dt>Nights</dt><dd>10</dd><dt>Travellers</dt><dd>2 adults</dd><dt>Budget</dt><dd>₹4,00,000</dd><dt>Interests</dt><dd>Museums</dd><dt>Flexibility</dt><dd>±2 days</dd></dl>
                  </div>
                </div>
              </article>

              <article className="panel step">
                <span className="station">02</span>
                <figure><img loading="lazy" decoding="async" data-img="florence" src={IMG.florence} alt="Florence at sunset with the cathedral dome over the rooftops" /><span className="tag">Florence</span></figure>
                <div className="step-copy">
                  <h3>Solve</h3>
                  <p>CP-SAT builds only itineraries that satisfy every hard constraint.</p>
                  <div className="ui">
                    <h4>Hard constraints on every option</h4>
                    <div className="chips"><span>✓ H1</span><span>✓ H2</span><span>✓ H3</span><span>✓ H4</span><span>✓ H5</span><span>✓ H6</span><span>✓ H7</span><span>✓ H8</span><span>✓ H9</span><span>✓ H10</span><span>✓ H11</span><span>✓ H12</span></div>
                  </div>
                </div>
              </article>

              <article className="panel step">
                <span className="station">03</span>
                <figure><img loading="lazy" decoding="async" data-img="paris" src={IMG.paris} alt="The Eiffel Tower lit at blue hour above Paris rooftops" /><span className="tag">Paris</span></figure>
                <div className="step-copy">
                  <h3>Guard</h3>
                  <p>Disruptions are matched to bookings by severity and money at risk.</p>
                  <div className="ui">
                    <h4>Illustrative alert</h4>
                    <div className="row"><strong>Paris closed, 15–17 Jun</strong><span className="pill hi">High</span></div>
                    <div className="row"><span>Hotel in Paris, 3 nights</span><span>Booked</span></div>
                    <div className="row"><span>Train Rome → Paris</span><span>Booked</span></div>
                    <div className="row"><span>Train Paris → Amsterdam</span><span>Booked</span></div>
                  </div>
                </div>
              </article>

              <article className="panel step">
                <span className="station">04</span>
                <figure><img loading="lazy" decoding="async" data-img="barcelona" src={IMG.barcelona} alt="The Sagrada Família at golden hour above Barcelona, with the sea behind" /><span className="tag">Barcelona, the reroute</span></figure>
                <div className="step-copy">
                  <h3>Repair</h3>
                  <p>Booked items are locked and the cheapest valid fix is solved.</p>
                  <div className="ui">
                    <div className="row"><span><Lock />Rome, 3 nights</span><span className="pill kept">Kept</span></div>
                    <div className="row"><span><span className="struck">Paris</span> → <strong>Barcelona</strong>, 3 nights</span><span className="pill re">Rerouted</span></div>
                    <div className="row"><span><Lock />Amsterdam, 2 nights</span><span className="pill kept">Kept</span></div>
                  </div>
                </div>
              </article>

              <article className="panel step">
                <span className="station">05</span>
                <figure><img loading="lazy" decoding="async" data-img="cloudsNight" src={IMG.cloudsNight} alt="A sea of clouds at dusk seen from above" /><span className="tag">Any assistant, anywhere</span></figure>
                <div className="step-copy">
                  <h3>Headless</h3>
                  <p>Every step is an MCP tool; actions need an approval token.</p>
                  <div className="ui term"><span className="p">&gt;</span> {'apply_repair {"proposal_id":"RP-0001"}'}<br /><span className="no">! refused</span> approval_required</div>
                </div>
              </article>
            </div>
          </section>

          {/* ============ FALL INTO PLACE ============ */}
          <section className="fall" aria-label="An itinerary assembling">
            <div className="fall-in">
              <div className="fall-copy">
                <h2 className="d">Watch the trip fall into place.</h2>
                <p>Every piece is checked against live inventory before you see it.</p>
                <p className="note">Example itinerary on synthetic inventory.</p>
              </div>
              <div className="board">
                <div className="tk k-flight"><span className="k">Flight</span><span className="r">DEL → FCO</span><span className="m">New Delhi to Rome</span><span className="dt">Jun<b>10</b></span></div>
                <div className="tk k-transfer"><span className="k">Transfer</span><span className="r">FCO → hotel</span><span className="m">Airport car, 2 adults</span><span className="dt">Jun<b>10</b></span></div>
                <div className="tk k-hotel"><span className="k">Hotel</span><span className="r">Rome, 3 nights</span><span className="m">Check-in after 14:00</span><span className="dt">Jun<b>10</b></span></div>
                <div className="tk k-rail"><span className="k">Rail</span><span className="r">Rome → Paris</span><span className="m">Connection checked</span><span className="dt">Jun<b>13</b></span></div>
                <div className="tk k-hotel"><span className="k">Hotel</span><span className="r">Paris, 3 nights</span><span className="m">Museum day fits opening hours</span><span className="dt">Jun<b>13</b></span></div>
                <div className="tk k-rail"><span className="k">Rail</span><span className="r">Paris → AMS</span><span className="m">Arrives before check-in</span><span className="dt">Jun<b>16</b></span></div>
                <div className="tk k-hotel"><span className="k">Hotel</span><span className="r">Amsterdam, 2 nights</span><span className="m">Within budget</span><span className="dt">Jun<b>16</b></span></div>
                <div className="tk k-flight"><span className="k">Flight</span><span className="r">AMS → DEL</span><span className="m">Home</span><span className="dt">Jun<b>18</b></span></div>
                <div className="verdict" role="status"><b>Checked</b><ul><li>H2 connections</li><li>H3 check-in</li><li>H5 budget</li><li>H12 prices</li></ul></div>
              </div>
            </div>
          </section>

          {/* ============ DISRUPTION ============ */}
          <section className="disrupt" id="evidence" aria-label="Disruption repair">
            <h2 className="d">Paris closed 15–17 Jun.</h2>
            <p className="sub">The trip is already booked. Surely locks what still works and solves for the cheapest valid fix.</p>
            <div className="alert" role="status"><i></i>City closed: Paris, 15–17 Jun. Repair proposed.</div>
            <div className="fboard" role="table" aria-label="Itinerary board after repair">
              <div className="frow h" role="row"><span role="columnheader">Date</span><span role="columnheader">City</span><span role="columnheader">Nights</span><span role="columnheader">Status</span></div>
              <div className="frow" role="row" data-final="kept"><span className="flap" role="cell" data-v="10 JUN"></span><span className="flap c-city" role="cell" data-v="ROME"></span><span className="flap" role="cell" data-v="3" data-len="2"></span><span className="flap c-st" role="cell" data-v="BOOKED" data-to="KEPT"></span></div>
              <div className="frow" role="row" data-final="re"><span className="flap" role="cell" data-v="13 JUN"></span><span className="flap c-city" role="cell" data-v="PARIS" data-to="BARCELONA"></span><span className="flap" role="cell" data-v="3" data-len="2"></span><span className="flap c-st" role="cell" data-v="BOOKED" data-to="REROUTED"></span></div>
              <div className="frow" role="row" data-final="kept"><span className="flap" role="cell" data-v="16 JUN"></span><span className="flap c-city" role="cell" data-v="AMSTERDAM"></span><span className="flap" role="cell" data-v="2" data-len="2"></span><span className="flap c-st" role="cell" data-v="BOOKED" data-to="KEPT"></span></div>
            </div>
            <div className="dstats">
              <div><b data-count="100" data-dec="0">100%</b><span>of trips kept</span></div>
              <div><b data-count="98.5" data-dec="1">98.5%</b><span>of booked value kept</span></div>
              <p>Illustrative board. Across 58 simulated trips hit by this event, Surely's repair kept every trip and 98.5% of booked value (eval/reports/impact_sim.json, synthetic).</p>
            </div>
          </section>

          {/* ============ AFTER THE BOOKING ============ */}
          <section className="after" id="after" aria-label="After the booking">
            <p className="kick">After the booking</p>
            <h2 className="d">Booked in December.<br />Kept alive until June.</h2>
            <p className="sub">Complex trips are booked months ahead, and most of the work comes after: airlines retime flights, hotels fail to reconfirm, prices drop, travellers change their minds. Surely watches every booking through TBO's APIs and turns each change into a priced, proved fix, inside rules TBO sets.</p>
            <div className="astats">
              <div><b data-count="113" data-dec="0" data-suf="/113">113/113</b><span>supplier changes caught before the flight or check-in date</span></div>
              <div><b data-pre="₹" data-count="38.8" data-dec="1" data-suf="L">₹38.8L</b><span>in penalties avoided against cancel-and-refund</span></div>
              <div><b data-pre="₹" data-count="3.1" data-dec="1" data-suf="L">₹3.1L</b><span>found in hotel price drops, shared by traveller, agent and platform</span></div>
              <div><b data-count="76" data-dec="0">76%</b><span>fewer paid API calls than checking every booking daily</span></div>
            </div>
            <div className="after-cta">
              <Link className="btn btn-solid" to="/watch"><span className="dot"></span>Open the control tower</Link>
            </div>
            <p className="src">60 synthetic trips booked 4 to 7 months ahead on a mock TBO platform with seeded supplier events (eval/reports/watch_sim.json). The control tower also opens the traveller app for each trip.</p>
          </section>

          {/* ============ PLACES ============ */}
          <section className="places" aria-label="Destinations">
            <div className="places-head">
              <h2 className="d">Where do you want to go?</h2>
              <p>The planner ranks destinations with an explainable recommender: interests, season and flight from DEL, scored against the budget.</p>
            </div>
            <div className="strip" role="region" tabIndex={0} aria-label="Destination cards, scroll sideways">
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="kyoto" src={IMG.kyoto} alt="A five-storey pagoda in morning mist, framed by red maple leaves" /><span className="num">Japan</span></div><h3>Kyoto</h3><span className="where">Temples and tea houses</span><p>Morning mist over the hills and maples turning red.</p></Link>
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="istanbul" src={IMG.istanbul} alt="A mosque silhouetted at sunset across the water, with a ferry and gulls" /><span className="num">Türkiye</span></div><h3>Istanbul</h3><span className="where">Two continents</span><p>Domes and minarets across the water, a ferry ride apart.</p></Link>
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="amsterdam" src={IMG.amsterdam} alt="Canal houses with lit windows reflected in a canal, bicycles on a bridge railing" /><span className="num">Netherlands</span></div><h3>Amsterdam</h3><span className="where">Canals and museums</span><p>Gabled houses, lit windows and a city that cycles.</p></Link>
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="dubai" src={IMG.dubai} alt="The Dubai skyline and Burj Khalifa reflected in still water at dusk" /><span className="num">UAE</span></div><h3>Dubai</h3><span className="where">Desert light</span><p>A skyline that glows at dusk, an easy hop from DEL.</p></Link>
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="paris" src={IMG.paris} alt="The Eiffel Tower lit at dusk over Paris rooftops" /><span className="num">France</span></div><h3>Paris</h3><span className="where">Museums and cafés</span><p>Long evenings, mansard roofs and a museum for every day.</p></Link>
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="rome" src={IMG.rome} alt="The Colosseum at dawn" /><span className="num">Italy</span></div><h3>Rome</h3><span className="where">Ancient streets</span><p>Three thousand years of city, best on foot at dawn.</p></Link>
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="barcelona" src={IMG.barcelona} alt="The Sagrada Família at golden hour" /><span className="num">Spain</span></div><h3>Barcelona</h3><span className="where">Gaudí and the sea</span><p>Spires, beaches and dinner that starts at ten.</p></Link>
              <Link className="card" to="/explore"><div className="ph"><img loading="lazy" decoding="async" data-img="florence" src={IMG.florence} alt="Florence cathedral dome at sunset" /><span className="num">Italy</span></div><h3>Florence</h3><span className="where">Renaissance art</span><p>The Uffizi, the Duomo and hills of cypress.</p></Link>
            </div>
            <p className="drag-hint">Drag or scroll sideways</p>
          </section>

          {/* ============ HEADLESS ============ */}
          <section className="headless" aria-label="MCP access">
            <div className="headless-grid">
              <div>
                <h2 className="d">Any AI assistant can call it. None can approve it.</h2>
                <p className="sub">Every step is exposed as an MCP tool. Planning and proposing are open; booking changes wait for a human's approval token.</p>
                <p className="src">Recorded over MCP over stdio against synthetic inventory. Client configuration: docs/MCP.md.</p>
              </div>
              <div className="console">
                <div className="bar"><i></i><i></i><i></i><span>surely mcp</span></div>
                <pre id="console" role="log" aria-label="MCP session log"></pre>
              </div>
            </div>
          </section>

          {/* ============ FINALE ============ */}
          <section className="finale" id="copilot" aria-label="Open the planner">
            <canvas className="sky" id="sky-final" aria-hidden="true"></canvas>
            <img className="sky-img" data-img="cloudsNight" src={IMG.cloudsNight} alt="" />
            <h2 className="mark"><span className="sr">Surely</span><span aria-hidden="true">SURELY</span><svg viewBox="0 0 1000 200" preserveAspectRatio="none" aria-hidden="true"><path d="M0 120 C120 40 220 190 340 110 S560 30 660 120 S860 170 1000 70" /></svg></h2>
            <p className="tag">Every trip, provably possible.</p>
            <Link className="btn btn-solid" to="/planner" data-copilot=""><span className="dot"></span><ShinyText text="Open the planner" color="#74213A" shineColor="#F2A23C" speed={2.6} /></Link>
            <Link className="btn btn-ghost after-link" to="/watch">Open the control tower</Link>
            <div className="foot"><span>Surely by Team Low Cortisol, VoyageHack 4.0</span><span>Inventory on this page is synthetic. Figures are read from eval/reports.</span></div>
          </section>
        </div>
      </main>
    </div>
  );
}
