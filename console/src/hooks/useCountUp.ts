/**
 * Count-up for the cost meter.
 *
 * Act 3 beat: count from 0 to the live burn over ~800ms, then track the real
 * value continuously.
 *
 * Runs ONCE, on the first non-zero target. After that it tracks the true value
 * directly — continuing to ease would make the meter lag the data, and the
 * whole point of the meter is that it reads as live telemetry rather than as an
 * animation. Re-triggering mid-demo looks like a bug.
 */

import { useEffect, useRef, useState } from "react";

const DEFAULT_MS = 800;

/** expo-out, matching --ease-expo-out. */
function easeExpoOut(t: number): number {
  return t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true
  );
}

export function useCountUp(target: number, durationMs: number = DEFAULT_MS): number {
  const [value, setValue] = useState(0);
  const introDone = useRef(false);
  const frame = useRef<number | null>(null);

  useEffect(() => {
    if (target <= 0) return;

    // After the intro, track the truth. No easing, no lag.
    if (introDone.current || prefersReducedMotion()) {
      introDone.current = true;
      setValue(target);
      return;
    }

    introDone.current = true;
    const start = performance.now();
    const from = 0;

    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      setValue(from + (target - from) * easeExpoOut(t));
      if (t < 1) frame.current = requestAnimationFrame(tick);
    };
    frame.current = requestAnimationFrame(tick);

    return () => {
      if (frame.current !== null) cancelAnimationFrame(frame.current);
    };
  }, [target, durationMs]);

  return value;
}
