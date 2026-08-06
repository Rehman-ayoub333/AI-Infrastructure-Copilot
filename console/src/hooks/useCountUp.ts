/**
 * Odometer animation for the cost meter.
 *
 * Act 3 beat: count from $0.00 to the live burn rate over ~800ms, then track
 * the real value continuously.
 *
 * TODO F-06: implement.
 */

/**
 * Notes:
 * - requestAnimationFrame, ease with expo-out. NOT a CSS transition — you need
 *   per-frame numeric values to render digits.
 * - Never re-trigger the count-up on re-render. It runs once, on first non-zero
 *   value. Retriggering mid-demo looks like a bug.
 * - After the initial animation, track the true value directly. Do not keep
 *   easing — the meter must read as live telemetry, not as an animation.
 * - Respect prefers-reduced-motion: jump straight to the value.
 */
export function useCountUp(target: number, durationMs?: number): number {
  throw new Error("F-06");
}
