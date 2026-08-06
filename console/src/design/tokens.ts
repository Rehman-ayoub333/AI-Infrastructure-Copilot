/**
 * TS mirror of the CSS variables in index.css.
 *
 * Needed because chart libraries and inline SVG cannot read CSS custom
 * properties reliably. Keep these two files in sync — index.css is canonical,
 * docs/DESIGN.md is the reasoning.
 */

/** Surfaces. Note base is not #000 — projectors crush pure black. */
export const surface = {
  base: "#0A0B0D",
  panel: "#101216",
  elevated: "#171A1F",
  hairline: "#20242B",
  strong: "#2C3138",
} as const;

export const fg = {
  primary: "#F2F4F7",
  secondary: "#98A2B3",
  /** Units and chart furniture only. Never for read-critical text. */
  tertiary: "#5A626E",
} as const;

/**
 * The semantic five. Each means exactly one thing. Never reuse a colour
 * for a second meaning — the whole choreography depends on it.
 */
export const semantic = {
  /** Healthy. Unlit. The 95% case, and the point of the design. */
  nominal: "#3D4451",
  /** A detector fired. Act 1. */
  warn: "#F5A524",
  /** The agent is reasoning. Act 2. */
  agent: "#22D3EE",
  /** Money burning. Act 3. */
  critical: "#F04438",
  /** Ground truth confirms the diagnosis. Act 5. ONCE PER SESSION. */
  confirmed: "#12B76A",
} as const;

export const motion = {
  easeExpoOut: [0.16, 1, 0.3, 1] as const,
  micro: 0.12,
  panel: 0.24,
  reveal: 0.6,
  beat: 0.9,
  /** Per-item list stagger. Faster reads as a glitch, slower as sluggish. */
  stagger: 0.04,
} as const;

/** Acts. Derived in store.ts, never set directly. Drives all visual state. */
export const ACT = {
  NOMINAL: 0,
  DETECTION: 1,
  REASONING: 2,
  IMPACT: 3,
  ACTION: 4,
  CONFIRMATION: 5,
} as const;

export type Act = (typeof ACT)[keyof typeof ACT];

/** Accent colour for a given act. Act 0 is deliberately unlit. */
export const actAccent: Record<Act, string> = {
  [ACT.NOMINAL]: semantic.nominal,
  [ACT.DETECTION]: semantic.warn,
  [ACT.REASONING]: semantic.agent,
  [ACT.IMPACT]: semantic.critical,
  [ACT.ACTION]: semantic.critical,
  [ACT.CONFIRMATION]: semantic.confirmed,
};

/** Hard cap. See docs/FRONTEND.md section 5 — this is why Recharts is enough. */
export const CHART_MAX_POINTS = 300;

/** Fleet grid repaint ceiling. The eye cannot use more. */
export const FLEET_UPDATE_HZ = 10;
