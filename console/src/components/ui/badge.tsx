/**
 * Chip. RESTYLED FROM shadcn@canary ONTO OUR TOKENS — F-04.
 *
 * The generated version referenced shadcn's default palette (bg-primary,
 * text-primary-foreground, ...). Those tokens do not exist in our `@theme`, so
 * Tailwind v4 emits nothing for them and the chips render unstyled. Worse, they
 * would have introduced a second colour vocabulary alongside the semantic five.
 *
 * Rules from DESIGN.md this encodes:
 *   - 4px radius on inner elements, 8px reserved for panels
 *   - no drop shadows, hairline borders only
 *   - each semantic colour means exactly one thing; the variants below are
 *     named for the MEANING, not the colour
 */

import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export type BadgeTone = "neutral" | "warn" | "agent" | "critical" | "confirmed";

const TONE: Record<BadgeTone, string> = {
  neutral: "border-hairline text-fg-secondary",
  warn: "border-warn/40 text-warn",
  agent: "border-agent/40 text-agent",
  critical: "border-critical/40 text-critical",
  confirmed: "border-confirmed/40 text-confirmed",
};

export function Badge({
  tone = "neutral",
  className,
  children,
  ...rest
}: HTMLAttributes<HTMLSpanElement> & {
  tone?: BadgeTone;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      {...rest}
      className={cn(
        "inline-flex items-center rounded-[4px] border px-1.5 py-0.5",
        "font-mono text-[11px] leading-none tracking-wide uppercase",
        TONE[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}
