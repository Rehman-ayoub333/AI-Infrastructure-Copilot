/**
 * Display formatters.
 *
 * Formatting lives here, not in components, so the demo's numbers are
 * consistent everywhere and can be fixed in one place at 2am.
 */

/**
 * "1,225.40 GPU-h" — the headline waste figure.
 *
 * THE METER READS IN GPU-HOURS, NOT DOLLARS. No GPU-hour price for this
 * hardware is cited anywhere in the project, and wasted GPU-hours are measured
 * directly from the trace while a price is not in the trace at all. See
 * `CostImpact` in models.py.
 *
 * Not abbreviated to "1.2k GPU-h": the precision is part of why it reads as
 * measured rather than estimated.
 */
export function gpuHours(value: number): string {
  return `${value.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} GPU-h`;
}

/**
 * "$312.40" — always 2dp, always grouped.
 *
 * Only ever rendered when the operator configured a price WITH a source; the
 * backend sends null otherwise. Never substitute a default console-side.
 */
export function usd(value: number): string {
  return `$${value.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

/** "1m 30s" / "90s" / "2h 14m" — for time-to-detect. */
export function duration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) {
    const rem = s % 60;
    return rem === 0 ? `${m}m` : `${m}m ${rem}s`;
  }
  const h = Math.floor(m / 60);
  const remM = m % 60;
  return remM === 0 ? `${h}h` : `${h}h ${remM}m`;
}

/** "4.1%" — 1dp by default. Used for degradation and divergence. */
export function percent(fraction: number, digits = 1): string {
  return `${(fraction * 100).toFixed(digits)}%`;
}

/** "+12.3%" / "−4.5%" — signed, for divergence from a cohort or baseline. */
export function signedPercent(pct: number, digits = 1): string {
  const sign = pct >= 0 ? "+" : "−"; // U+2212 MINUS, not a hyphen
  return `${sign}${Math.abs(pct).toFixed(digits)}%`;
}

/** "+6.6pp" — percentage POINTS. Deltas are pp, levels are %. */
export function pp(points: number, digits = 2): string {
  const sign = points >= 0 ? "+" : "−";
  return `${sign}${Math.abs(points).toFixed(digits)}pp`;
}

/**
 * "78%" — confidence, 0dp. NEVER ROUNDS UP. A 78 shown as 80 is a lie, and a
 * 0.55 shown as 60% would undo the calibration claim that is the strongest
 * thing we have (AI_AGENT_DESIGN section 9).
 */
export function confidence(fraction: number): string {
  return `${Math.floor(fraction * 100)}%`;
}

/** "rank 0" / "rank 0 · m-1934" — worker id, mono-friendly. */
export function deviceLabel(rank: number | null, node?: string | null): string {
  const r = rank === null ? "rank ?" : `rank ${rank}`;
  return node ? `${r} · ${node}` : r;
}

/** "t+0510s" — elapsed marker matching the headless CLI's timeline output. */
export function elapsed(seconds: number): string {
  return `t+${Math.max(0, Math.round(seconds)).toString().padStart(4, "0")}s`;
}

/** "silent_straggler" -> "SILENT STRAGGLER". Fault classes are shown loud. */
export function faultLabel(faultClass: string): string {
  return faultClass.replace(/_/g, " ").toUpperCase();
}
