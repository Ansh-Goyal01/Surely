import "./story.css";

import Lenis from "lenis";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { fullMotion, gsap, ScrollTrigger } from "../motion/gsap";
import { Hero, Preloader } from "./hero";
import { BlockWipe, CityWall, FlyThrough, ThreadSnake, TicketsFall } from "./scenes";
import { Close, DestinationArc, Disruption, Headless, ThreeOptions } from "./scenes2";

/** /story: one continuous scroll, in the order of the UI addendum section 4. */
export default function StoryPage() {
  const [ready, setReady] = useState(false);
  const onDone = useCallback(() => setReady(true), []);

  useEffect(() => {
    if (!fullMotion()) return;
    // Lenis drives the GSAP ticker so ScrollTrigger and smooth scroll agree (addendum section 1).
    const lenis = new Lenis();
    lenis.on("scroll", ScrollTrigger.update);
    const tick = (t: number) => lenis.raf(t * 1000);
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);
    return () => { gsap.ticker.remove(tick); lenis.destroy(); };
  }, []);

  return (
    <div className="story">
      <Preloader onDone={onDone} />
      <header className="story-nav code">
        <Link to="/story">STORY</Link><Link to="/app">COPILOT</Link><Link to="/app">EVIDENCE</Link>
      </header>
      <main>
        <Hero go={ready} />
        <FlyThrough />
        <BlockWipe />
        <CityWall />
        <ThreadSnake />
        <TicketsFall />
        <ThreeOptions />
        <DestinationArc />
        <Disruption />
        <Headless />
        <Close />
      </main>
      <footer className="story-foot code">SUTRA · synthetic inventory · every figure on this page is read from eval/reports or computed live · simulated</footer>
    </div>
  );
}
