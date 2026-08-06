/**
 * Display formatters.
 *
 * Formatting lives here, not in components, so the demo's numbers are
 * consistent everywhere and can be fixed in one place at 2am.
 *
 * TODO F-02: implement.
 */

/**
 * "$312.40" — always 2dp, always grouped.
 * The cost meter is the number judges repeat afterwards. Do not abbreviate it
 * to "$312" or "$0.3k"; the precision is part of why it reads as measured
 * rather than estimated.
 */
export function usd(value: number): string {
  throw new Error("F-02");
}

/** "1m 30s" / "90s" / "2h 14m" — for time-to-detect. */
export function duration(seconds: number): string {
  throw new Error("F-02");
}

/** "4.1%" — 1dp. Used for degradation and divergence. */
export function percent(fraction: number, digits?: number): string {
  throw new Error("F-02");
}

/** "78%" — confidence, 0dp. Never round up. A 78 shown as 80 is a lie. */
export function confidence(fraction: number): string {
  throw new Error("F-02");
}

/** "gpu-0031 · gpu-3" — node + device, mono-friendly. */
export function deviceLabel(nodeId: string, deviceId?: string | null): string {
  throw new Error("F-02");
}

/** "t+0510s" — elapsed marker matching the headless CLI's timeline output. */
export function elapsed(seconds: number): string {
  throw new Error("F-02");
}
