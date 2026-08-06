/**
 * Shared panel frame. Every module in the bento sits in one of these.
 *
 * Instrument bento: hairline border, no drop shadow, no floating card, no
 * translucency. Panels sit flush in a grid like modules in a rack.
 *
 * TODO F-10: implement.
 */

import type { ReactNode } from "react";

export interface PanelProps {
  /** Uppercase, tracking-wide, 12px, fg-secondary. Sits top-left, inside the border. */
  label: string;
  /** Optional right-aligned metadata in the label row (mono, fg-tertiary). */
  meta?: ReactNode;
  /**
   * Border colour. Defaults to hairline. Panels use this to carry act state —
   * DiagnosisPanel shifts to `agent` cyan while the agent reasons.
   * Transition at --duration-panel.
   */
  accent?: string;
  className?: string;
  children: ReactNode;
}

export function Panel(_props: PanelProps) {
  throw new Error("F-10");
}
