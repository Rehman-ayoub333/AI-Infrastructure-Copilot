/**
 * Shared panel frame. Every module in the bento sits in one of these.
 *
 * Instrument bento: hairline border, no drop shadow, no floating card, no
 * translucency. Panels sit flush in a grid like modules in a rack.
 *
 * `accent` is how a panel carries act state — DiagnosisPanel shifts its border
 * to `agent` cyan while the agent reasons. It transitions at --duration-panel
 * so the change reads as a state change rather than a repaint.
 */

import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface PanelProps {
  /** Uppercase, tracking-wide, 12px, fg-secondary. Sits top-left, inside the border. */
  label: string;
  /** Optional right-aligned metadata in the label row (mono, fg-tertiary). */
  meta?: ReactNode;
  /** Border colour. Defaults to hairline. */
  accent?: string;
  className?: string;
  /** Only EvidenceChain sets this. Nothing else in the console scrolls. */
  bodyClassName?: string;
  children: ReactNode;
}

export function Panel({ label, meta, accent, className, bodyClassName, children }: PanelProps) {
  return (
    <section
      className={cn(
        "flex min-h-0 flex-col rounded-[8px] border border-hairline bg-panel",
        "transition-colors duration-[--duration-panel] ease-[--ease-expo-out]",
        className,
      )}
      // Inline because the accent is a runtime token from design/tokens.ts, not
      // a Tailwind class — chart libraries and SVG cannot read CSS custom
      // properties reliably, so tokens.ts is the shared source.
      style={accent ? { borderColor: accent } : undefined}
    >
      <header className="flex shrink-0 items-baseline justify-between px-3 pt-2.5 pb-2">
        <h2 className="text-[12px] font-medium tracking-wide text-fg-secondary uppercase">
          {label}
        </h2>
        {meta ? <div className="font-mono text-[11px] text-fg-tertiary">{meta}</div> : null}
      </header>
      <div className={cn("min-h-0 flex-1 px-3 pb-3", bodyClassName)}>{children}</div>
    </section>
  );
}
