// The one place GSAP plugins are registered (UI addendum section 1), plus the switches every animated
// piece reads: prefers-reduced-motion and ?demo=safe both turn off warps, flicker and scrubbed scenes.
import gsap from "gsap";
import { CustomEase } from "gsap/CustomEase";
import { Draggable } from "gsap/Draggable";
import { DrawSVGPlugin } from "gsap/DrawSVGPlugin";
import { Flip } from "gsap/Flip";
import { InertiaPlugin } from "gsap/InertiaPlugin";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";
import { ScrambleTextPlugin } from "gsap/ScrambleTextPlugin";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitText } from "gsap/SplitText";

gsap.registerPlugin(ScrollTrigger, SplitText, DrawSVGPlugin, MotionPathPlugin, Flip, Draggable, InertiaPlugin,
  ScrambleTextPlugin, CustomEase);

export { gsap, ScrollTrigger, SplitText, Flip, Draggable, DrawSVGPlugin, MotionPathPlugin, ScrambleTextPlugin };

/** True when the visitor asked for less motion. Scrubbed scenes become short fades. */
export const prefersReducedMotion = (): boolean =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** True with ?demo=safe: every WebGL piece uses its static fallback (demo safety, addendum section 6). */
export const isSafeMode = (): boolean =>
  typeof window !== "undefined" && new URLSearchParams(window.location.search).get("demo") === "safe";

/** Motion that needs the GPU or large scrubbed distances runs only when neither switch is on. */
export const fullMotion = (): boolean => !prefersReducedMotion() && !isSafeMode();

export const webglAvailable = (): boolean => {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
};

export const useWebGL = (): boolean => fullMotion() && webglAvailable();
