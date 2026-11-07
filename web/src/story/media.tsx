import { useEffect, useRef } from "react";
import { createNoise3D } from "simplex-noise";

import { fullMotion } from "../motion/gsap";

/** Warm-graded stand-ins for destination photos. Real Unsplash photos go in web/public/media/ (docs/LICENSES.md);
 *  until then each placeholder says so, so nothing passes as a photograph it is not. */
const TONES: Record<string, [string, string]> = {
  Rome: ["#b9714f", "#722f37"], Florence: ["#c98a5a", "#8a3b42"], Barcelona: ["#d09a64", "#722f37"],
  Paris: ["#a9707a", "#5a242b"], Amsterdam: ["#b98a7a", "#6b3038"], Kyoto: ["#c47f78", "#722f37"],
  Dubai: ["#d6a86c", "#7a3a33"], Clouds: ["#f0d9d0", "#d7a7b1"], Departures: ["#8a4a4f", "#3f1a1f"],
};

export function Photo({ label, className = "", children }: { label: string; className?: string; children?: React.ReactNode }) {
  const [a, b] = TONES[label] ?? ["#c98a5a", "#722f37"];
  return (
    <div className={`photo ${className}`} role="img" aria-label={`${label} (placeholder image)`}
      style={{ background: `radial-gradient(120% 90% at 30% 20%, ${a}, ${b})` }}>
      <span className="code photo-tag">{label.toUpperCase()} · PLACEHOLDER</span>
      {children}
    </div>
  );
}

/** BG: slow topographic contour lines from simplex noise, rose on cream at ~14% opacity.
 *  Static (drawn once) in safe mode / reduced motion; pauses while off-screen. */
export function ContourBg() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const w = 200, h = 120;
    canvas.width = w;
    canvas.height = h;
    const noise = createNoise3D(() => 0.42);
    const img = ctx.createImageData(w, h);
    const draw = (t: number) => {
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const n = noise(x * 0.018, y * 0.018, t) * 30;
        const line = Math.abs(n - Math.round(n)) < 0.07 ? 1 : 0;
        const i = (y * w + x) * 4;
        img.data[i] = 215; img.data[i + 1] = 167; img.data[i + 2] = 177; img.data[i + 3] = line * 255;
      }
      ctx.putImageData(img, 0, 0);
    };
    draw(0);
    if (!fullMotion()) return;
    let raf = 0, visible = true;
    const start = performance.now();
    const loop = (now: number) => {
      if (visible) draw(((now - start) / 1000) * 0.025);
      raf = requestAnimationFrame(loop);
    };
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(canvas);
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); io.disconnect(); };
  }, []);
  return <canvas ref={ref} className="contour" aria-hidden="true" />;
}
